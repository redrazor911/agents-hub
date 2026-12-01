"""Run the local cabinet with Python 3.9+."""

import argparse
from contextlib import closing
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import sqlite3
from urllib.parse import parse_qs, urlsplit

from .cabinet import ACCOUNTS, CabinetError, cabinet_state, change, choice, identity, require
from .demo_data import seed, upgrade
from . import lesson_assistant as lesson
from . import task_bank
from .lesson_source import extract_source


ROOT = Path(__file__).resolve().parent
ASSETS = {
    "/": ("index.html", "text/html"),
    "/style.css": ("style.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
    "/views.js": ("views.js", "text/javascript"),
    "/lesson-view.js": ("lesson-view.js", "text/javascript"),
    "/task-bank-view.js": ("task-bank-view.js", "text/javascript"),
}
SESSION_COOKIE = "methodist_demo"


class Store:
    def __init__(self, path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as connection, connection:
            connection.execute("CREATE TABLE IF NOT EXISTS cabinet (id INTEGER PRIMARY KEY, body TEXT NOT NULL)")
            connection.execute("INSERT OR IGNORE INTO cabinet VALUES (1, ?)", (json.dumps(seed()),))
            state = json.loads(connection.execute("SELECT body FROM cabinet WHERE id = 1").fetchone()[0])
            if upgrade(state):
                connection.execute("UPDATE cabinet SET body = ? WHERE id = 1", (json.dumps(state),))

    def run(self, operation, write=False):
        with closing(sqlite3.connect(self.path)) as connection, connection:
            if write:
                connection.execute("BEGIN IMMEDIATE")
            body = connection.execute("SELECT body FROM cabinet WHERE id = 1").fetchone()[0]
            state = json.loads(body)
            result = operation(state)
            if write:
                connection.execute("UPDATE cabinet SET body = ? WHERE id = 1", (json.dumps(state),))
            return result


class CabinetServer(ThreadingHTTPServer):
    def __init__(self, port, database, model_port=None):
        self.store = Store(database)
        self.sessions = {}
        self.model_port = model_port
        super().__init__(("127.0.0.1", port), Handler)
        port = self.server_port
        self.hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}


class Handler(BaseHTTPRequestHandler):
    def route(self):
        return urlsplit(self.path).path

    def token(self):
        try:
            jar = SimpleCookie(self.headers.get("Cookie", ""))
        except CookieError:
            return None
        cookie = jar.get(SESSION_COOKIE)
        return cookie.value if cookie else None

    def respond(self, status, body, kind, cookie=None, attachment=False):
        self.send_response(status)
        self.send_header("Content-Type", kind if attachment else kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        if attachment:
            self.send_header("Content-Disposition", 'attachment; filename="komplekt-uroka.zip"')
        self.end_headers()
        self.wfile.write(body)

    def reply(self, result, status=200, cookie=None):
        self.respond(status, json.dumps(result, ensure_ascii=False).encode("utf-8"), "application/json", cookie)

    def read_body(self, limit=131072):
        length = self.headers.get("Content-Length", "")
        require(length.isascii() and length.isdecimal() and len(length) <= 7 and int(length) <= limit,
                "Недопустимый размер запроса.")
        try:
            data = json.loads(self.rfile.read(int(length)))
        except (ValueError, UnicodeError):
            raise CabinetError("Ожидаются данные JSON.") from None
        require(isinstance(data, dict), "Ожидается объект JSON.")
        return data

    def session_identity(self, store, account):
        value = store.run(lambda state: identity(state, account))
        if value is not None:
            value["lesson_mode"] = "model" if self.server.model_port else "sections"
        return value

    def mutate(self, store, account, token, data):
        action = data.get("action")
        if action == "lessonTalk":
            topic, current = store.run(lambda state: lesson.session(state, account, data))
            turn = lesson.compose(topic, current, data, self.server.model_port)
            return store.run(
                lambda state: lesson.save_turn(state, self.server.sessions.get(token), data, turn), write=True,
            )
        if action == "approveLesson":
            return store.run(lambda state: lesson.approve(state, account, data), write=True)
        if action == "saveBankTask":
            return store.run(lambda state: task_bank.save_task(state, account, data), write=True)
        return store.run(lambda state: change(state, account, data), write=True)

    def dispatch(self, post=False):
        try:
            host = self.headers.get("Host")
            require(host in self.server.hosts, "Недопустимый адрес сервера.", 403)
            origin = self.headers.get("Origin")
            require(not post or origin is None or origin == f"http://{host}", "Недопустимый источник запроса.", 403)
            route = self.route()
            store = self.server.store
            token = self.token()
            account = self.server.sessions.get(token)

            if not post and route in ASSETS:
                name, kind = ASSETS[route]
                self.respond(200, (ROOT / "web" / name).read_bytes(), kind)
            elif not post and route == "/api/session":
                self.reply(self.session_identity(store, account))
            elif not post and route == "/api/state":
                self.reply(store.run(lambda state: cabinet_state(state, account)))
            elif not post and route == "/api/lesson/export":
                query = parse_qs(urlsplit(self.path).query)
                topic = query.get("topic", [""])[0]
                digest = query.get("digest", [""])[0]
                archive = store.run(lambda state: lesson.download(state, account, topic, digest))
                self.respond(200, archive, "application/zip", attachment=True)
            elif post and route == "/api/session":
                account = choice(self.read_body(), "account", ACCOUNTS)
                self.server.sessions.pop(token, None)
                token = secrets.token_urlsafe(32)
                self.server.sessions[token] = account
                cookie = f"{SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict"
                self.reply(self.session_identity(store, account), cookie=cookie)
            elif post and route == "/api/logout":
                self.server.sessions.pop(token, None)
                self.reply(None, cookie=f"{SESSION_COOKIE}=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict")
            elif post and route == "/api/change":
                self.reply(self.mutate(store, account, token, self.read_body()))
            elif post and route == "/api/lesson/source":
                store.run(lambda state: lesson.check_access(state, account))
                data = self.read_body(2900000)
                store.run(lambda state: lesson.session(state, account, data))
                source = extract_source(data)
                self.reply(store.run(
                    lambda state: lesson.attach(state, self.server.sessions.get(token), data, source), write=True,
                ))
            elif post and route == "/api/tasks/import":
                data = self.read_body(5700000)
                store.run(lambda state: task_bank.methodist_topic(state, account, data))
                upload = task_bank.scan_upload(data)
                self.reply(store.run(
                    lambda state: task_bank.stage_upload(state, self.server.sessions.get(token), data, upload),
                    write=True,
                ))
            else:
                self.reply({"error": "Страница или операция не найдена."}, 404)
        except CabinetError as error:
            self.reply({"error": str(error)}, error.status)
        except sqlite3.Error:
            self.reply({"error": "Локальная база недоступна. Повтори попытку."}, 503)

    def do_GET(self):
        self.dispatch()

    def do_POST(self):
        self.dispatch(post=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8081)
    parser.add_argument("--database", type=Path, default=ROOT.parent / ".prototype" / "cabinet.sqlite3")
    parser.add_argument("--model-port", type=int, help="Порт локального сервера модели на 127.0.0.1.")
    args = parser.parse_args()
    if args.model_port is not None and not 1 <= args.model_port <= 65535:
        parser.error("Порт модели должен быть от 1 до 65535.")
    with CabinetServer(args.port, args.database, args.model_port) as server:
        print(f"Кабинет: http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
