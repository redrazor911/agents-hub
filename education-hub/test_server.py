import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path

from server import HubServer, test_credentials


class Session:
    def __init__(self, port):
        self.port = port
        self.cookie = None

    def request(self, action, body=None, origin=None):
        headers = {"Origin": origin or f"http://127.0.0.1:{self.port}"}
        if self.cookie:
            headers["Cookie"] = self.cookie
        if body is not None:
            headers["Content-Type"] = "application/json"
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=4)
        try:
            connection.request("GET" if body is None else "POST", "/api/" + action,
                               body=None if body is None else json.dumps(body), headers=headers)
            response = connection.getresponse()
            cookie = response.getheader("Set-Cookie")
            if cookie:
                self.cookie = cookie.split(";", 1)[0]
            return response.status, json.loads(response.read())
        finally:
            connection.close()


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name)
        self.accounts = test_credentials(self.path / "accounts.json")
        self.start()

    def start(self):
        self.server = HubServer(0, self.path / "hub.sqlite3", self.accounts)
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02})
        self.thread.start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def tearDown(self):
        self.stop()
        self.directory.cleanup()

    def login(self, username):
        client = Session(self.server.server_port)
        status, _ = client.request("login", {"username": username, "password": self.accounts[username]})
        self.assertEqual(status, 200)
        return client

    def state(self, client):
        status, result = client.request("state")
        self.assertEqual(status, 200, result)
        return result

    def change(self, client, action, expected=200, **body):
        body.setdefault("actor", self.state(client)["username"])
        status, result = client.request(action, body)
        self.assertEqual(status, expected, result)
        return result

    def publish(self, user, name, theory):
        source = self.change(user, "source", name="Урок.md", contents=theory)["source"]
        draft = self.change(user, "draft", sourceId=source["id"])["draft"]
        return self.change(user, "publish", draftId=draft["id"], title=name, theory=draft["theory"])["lesson"]

    def test_accounts_roles_school_scope_and_logout(self):
        self.assertEqual(len(self.accounts), 6)
        outsider = Session(self.server.server_port)
        self.assertEqual(outsider.request("state")[0], 401)
        for username in self.accounts:
            client = self.login(username)
            school, role = username.split("-")
            state = self.state(client)
            self.assertEqual(state["role"], role)
            self.assertEqual(state["school"]["group"], "7А" if school == "north" else "7Б")

        east = self.login("east-methodist")
        east_lesson = self.publish(east, "Восток", "Текст только школы № 18")
        east_teacher = self.login("east-teacher")
        east_assignment = self.change(east_teacher, "assign", lessonId=east_lesson["id"])["assigned"]
        north = self.login("north-methodist")
        north_lesson = self.publish(north, "Север", "Текст только школы № 5")
        north_teacher = self.login("north-teacher")
        north_assignment = self.change(north_teacher, "assign", lessonId=north_lesson["id"])["assigned"]
        north_student = self.login("north-student")
        east_student = self.login("east-student")

        for user in (north, north_teacher, north_student):
            self.assertNotIn("Текст только школы № 18", json.dumps(self.state(user), ensure_ascii=False))
        self.assertNotIn("draft", self.state(north_student))
        self.assertNotIn("source", self.state(north_teacher))
        self.change(north_teacher, "assign", 409, lessonId=east_lesson["id"])
        self.change(north_student, "attempt", 409, assignmentId=east_assignment["id"], attempts=0, answer="1")
        self.change(north_student, "source", 403, name="Test.txt", contents="Текст")
        self.change(north, "assign", 403, lessonId=north_lesson["id"])
        self.change(north, "source", 409, actor="east-methodist", sample=True)
        self.assertEqual(self.state(north_student)["assigned"]["id"], north_assignment["id"])
        self.assertEqual(self.state(east_student)["attempts"], 0)
        self.assertEqual(self.state(east)["lesson"]["id"], east_lesson["id"])
        self.assertEqual(403, north.request("source", {"actor": "north-methodist", "sample": True},
                                           origin="http://localhost:9999")[0])
        old_cookie = north.cookie
        self.assertEqual(north.request("logout", {})[0], 200)
        north.cookie = old_cookie
        self.assertEqual(north.request("state")[0], 401)

    def test_attempts_revision_retry_and_restart(self):
        methodist = self.login("north-methodist")
        teacher = self.login("north-teacher")
        student = self.login("north-student")
        first = self.publish(methodist, "Первый урок", "Первое правило")
        assigned = self.change(teacher, "assign", lessonId=first["id"])["assigned"]
        result = self.change(student, "attempt", assignmentId=assigned["id"], attempts=0, answer="0")
        self.assertIn("только слева", result["feedback"])
        self.assertIsNone(result["feedbackSource"])
        self.change(student, "attempt", 409, assignmentId=assigned["id"], attempts=0, answer="0")
        self.change(teacher, "assign", lessonId=first["id"])
        self.assertEqual(self.state(teacher)["attempts"], 1)
        self.change(student, "attempt", assignmentId=assigned["id"], attempts=1, answer="1")
        solved = self.change(student, "attempt", assignmentId=assigned["id"], attempts=2, answer="4")
        self.assertTrue(solved["solved"])
        second = self.publish(methodist, "Второй урок", "Новое правило")
        self.assertEqual(self.state(student)["assigned"]["lessonId"], first["id"])
        self.assertNotIn("lesson", self.state(student))
        self.assertEqual(self.state(teacher)["attempts"], 3)
        new_assignment = self.change(teacher, "assign", lessonId=second["id"])["assigned"]
        self.change(teacher, "assign", 409, lessonId=first["id"])
        self.change(student, "attempt", 409, assignmentId=assigned["id"], attempts=3, answer="1")
        self.assertEqual(self.state(student)["attempts"], 0)
        self.stop()
        self.start()
        self.assertEqual(self.accounts, test_credentials(self.path / "accounts.json"))
        restarted = self.login("north-student")
        self.assertEqual(self.state(restarted)["assigned"]["id"], new_assignment["id"])
        with self.server.learning.connect() as database:
            self.assertEqual(database.execute("SELECT COUNT(*) FROM attempts WHERE assignment_id = ?",
                                              (assigned["id"],)).fetchone()[0], 3)

    def test_parallel_draft_keeps_latest_save(self):
        methodist = self.login("east-methodist")
        source = self.change(methodist, "source", sample=True)["source"]
        old = self.change(methodist, "draft", sourceId=source["id"])["draft"]
        saved = self.change(methodist, "save", draftId=old["id"], title="Мой урок", theory=old["theory"])["draft"]
        self.change(methodist, "publish", 409, draftId=old["id"], title="Старый текст", theory=old["theory"])
        self.assertEqual(self.state(methodist)["draft"], saved)


if __name__ == "__main__":
    unittest.main()
