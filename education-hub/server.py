import argparse
import json
import os
import secrets
import threading
import time
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from learning import Learning, Rejected, require
from school_data import ROLES, SCHOOLS


ROOT = Path(__file__).resolve().parent
COOKIE = "hub_session"
SESSION_SECONDS = 8 * 60 * 60
ASSETS = {
    "/": (ROOT / "local_web" / "index.html", "text/html"),
    "/app.js": (ROOT / "local_web" / "app.js", "text/javascript"),
    "/style.css": (ROOT / "dist" / "style.css", "text/css"),
}


def test_credentials(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        accounts = {f"{school}-{role}": secrets.token_urlsafe(12) for school in SCHOOLS for role in ROLES}
        temporary = path.with_name(path.name + "." + secrets.token_hex(6) + ".tmp")
        try:
            with temporary.open("x", encoding="utf-8") as output:
                json.dump(accounts, output, indent=2)
                output.write("\n")
            try:
                os.link(temporary, path)
            except FileExistsError:
                pass
        finally:
            temporary.unlink(missing_ok=True)
    return json.loads(path.read_text(encoding="utf-8"))


class HubServer(ThreadingHTTPServer):
    def __init__(self, port, database, accounts):
        self.learning = Learning(database)
        self.accounts = accounts
        self.sessions = {}
        self.session_lock = threading.Lock()
        super().__init__(("127.0.0.1", port), Handler)

    def login(self, data, previous):
        username, password = data.get("username"), data.get("password")
        require(isinstance(username, str) and isinstance(password, str), 400, "Введите логин и пароль.")
        expected = self.accounts.get(username, "")
        valid = secrets.compare_digest(expected.encode(), password.encode("utf-8", errors="replace"))
        require(expected and valid, 401, "Проверьте логин и пароль.")
        school, role = username.split("-", 1)
        require(school in SCHOOLS and role in ROLES, 401, "Тестовый вход не найден.")
        token = secrets.token_urlsafe(32)
        with self.session_lock:
            now = time.monotonic()
            self.sessions = {key: value for key, value in self.sessions.items() if value[1] > now}
            self.sessions.pop(previous, None)
            self.sessions[token] = ((school, role, username), now + SESSION_SECONDS)
        return token

    def identity(self, token):
        session = self.sessions.get(token)
        require(session and session[1] > time.monotonic(), 401, "Войдите в тестовую учётную запись.")
        return session[0]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, _format, *_args):
        pass

    def reply(self, status, body, content_type, cookie=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        if cookie is not None:
            self.send_header("Set-Cookie", f"{COOKIE}={cookie}; Path=/; HttpOnly; SameSite=Strict; "
                             f"Max-Age={SESSION_SECONDS if cookie else 0}")
        self.end_headers()
        self.wfile.write(body)

    def json(self, status, value, cookie=None):
        self.reply(status, json.dumps(value, ensure_ascii=False).encode("utf-8"), "application/json", cookie)

    def token(self):
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
        except CookieError:
            return None
        return cookie[COOKIE].value if COOKIE in cookie else None

    def body(self):
        require(self.headers.get_content_type() == "application/json", 415, "Ожидается JSON.")
        try:
            length = int(self.headers.get("Content-Length", "0"))
            require(0 < length <= 100000, 413, "Проверьте размер запроса.")
            data = json.loads(self.rfile.read(length).decode("utf-8"))
            require(isinstance(data, dict), 400, "Ожидается объект JSON.")
            return data
        except (ValueError, UnicodeError):
            raise Rejected(400, "Не удалось прочитать запрос.")

    def dispatch(self, write):
        port = self.server.server_port
        host = self.headers.get("Host")
        require(host in (f"127.0.0.1:{port}", f"localhost:{port}"), 403, "Откройте локальный адрес хаба.")
        if not write and self.path in ASSETS:
            file, content_type = ASSETS[self.path]
            self.reply(200, file.read_bytes(), content_type)
            return
        require(self.path.startswith("/api/") and "?" not in self.path, 404, "Страница не найдена.")
        token = self.token()
        if write:
            require(self.headers.get("Origin") == f"http://{host}", 403, "Запрос должен идти из окна хаба.")
            data = self.body()
            if self.path == "/api/login":
                token = self.server.login(data, token)
                self.json(200, {"ok": True}, token)
                return
            if self.path == "/api/logout":
                with self.server.session_lock:
                    self.server.sessions.pop(token, None)
                self.json(200, {"ok": True}, "")
                return
        else:
            require(self.path == "/api/state", 404, "Страница не найдена.")
        learning = self.server.learning
        with self.server.session_lock:
            identity = self.server.identity(token)
            with learning.connect(write) as db:
                if write:
                    require(data.get("actor") == identity[2], 409, "Учётная запись изменилась. Обновите страницу.")
                    result = learning.mutate(db, identity, self.path[len("/api/"):], data)
                else:
                    result = learning.state(db, identity)
        self.json(200, result)

    def handle_request(self, write):
        try:
            self.dispatch(write)
        except Rejected as error:
            self.json(error.status, {"error": str(error)})
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        self.handle_request(False)

    def do_POST(self):
        self.handle_request(True)


def main():
    parser = argparse.ArgumentParser(description="Локальный учебный хаб с вымышленными школами.")
    parser.add_argument("--port", type=int, default=8096)
    parser.add_argument("--data", type=Path, default=ROOT / ".local")
    args = parser.parse_args()
    credentials = args.data / "accounts.json"
    accounts = test_credentials(credentials)
    with HubServer(args.port, args.data / "hub.sqlite3", accounts) as server:
        print(f"Хаб: http://127.0.0.1:{server.server_port}/", flush=True)
        print(f"Тестовые входы: {credentials.resolve()}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
