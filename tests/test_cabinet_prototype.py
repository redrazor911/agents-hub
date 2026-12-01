"""Verify the local cabinet through its HTTP entry points."""

import base64
from http.cookiejar import CookieJar
from io import BytesIO
import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener
from zipfile import ZipFile

from prototype.server import CabinetServer, Store


class PrototypeTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.database = Path(directory.name) / "cabinet.sqlite3"
        server = CabinetServer(0, self.database)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}"

    def browser(self, account=None):
        opener = build_opener(HTTPCookieProcessor(CookieJar()))
        if account:
            self.request(opener, "/api/session", {"account": account})
        return opener

    def request(self, browser, path, payload=None, status=200):
        data = json.dumps(payload).encode() if payload is not None else None
        request = Request(self.url + path, data=data, headers={"Content-Type": "application/json"})
        try:
            response = browser.open(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            self.assertEqual(response.code, status)
            return json.load(response)

    def change(self, browser, action, status=200, **fields):
        return self.request(browser, "/api/change", {"action": action, **fields}, status)

    def test_access_changes_apply_to_existing_sessions(self):
        self.request(self.browser(), "/api/state", status=401)
        manager = self.browser("leader")
        guest = self.browser("guest")
        methodist = self.browser("methodist")
        self.request(guest, "/api/state", status=403)
        self.change(guest, "setAccess", status=403, account="guest", allowed=True)
        self.change(methodist, "setAccess", status=403, account="guest", allowed=True)
        self.change(manager, "setAccess", account="guest", allowed=True)
        self.assertTrue(self.request(guest, "/api/state")["topics"])
        self.change(manager, "setAccess", account="guest", allowed=False)
        self.request(guest, "/api/state", status=403)
        self.change(guest, "saveDraft", status=403, topic="loops", material="theory", revision=1, text="draft")

    def test_theory_and_task_drafts_publication_history_and_persistence(self):
        author = self.browser("methodist")
        student = self.browser("student")
        for kind in ("theory", "task"):
            original = self.request(student, "/api/state")["topics"][0]["materials"][kind]
            fields = {"topic": "variables", "material": kind}
            draft = "\nНовая версия: " + kind
            first = self.change(author, "saveDraft", **fields, revision=1, text=draft)
            self.assertEqual(first["topics"][0]["materials"][kind]["draft"]["text"], draft)
            self.change(author, "saveDraft", status=409, **fields, revision=1, text="stale copy")
            self.assertEqual(self.request(student, "/api/state")["topics"][0]["materials"][kind], original)
            self.change(author, "publishDraft", **fields, revision=2)
            published = self.request(student, "/api/state")["topics"][0]["materials"][kind]
            self.assertEqual((published["number"], published["text"]), (2, draft))
            self.change(author, "restoreVersion", **fields, revision=3, version=1)
            restored = Store(self.database).run(lambda state: state["topics"][0]["materials"][kind])
            self.assertEqual(len(restored["versions"]), 2)
            self.assertEqual(restored["draft"], {"text": original["text"], "source": 1})
            self.assertEqual(self.request(student, "/api/state")["topics"][0]["materials"][kind], published)

    def test_episode_decision_and_effect_share_topic_group_and_version(self):
        author = self.browser("methodist")
        manager = self.browser("leader")
        self.change(author, "saveDraft", topic="loops", material="theory", revision=1, text="Пример цикла.")
        self.change(author, "publishDraft", topic="loops", material="theory", revision=2)
        common = {"topic": "loops", "material": "theory", "version": 2, "date": "2026-11-22",
                  "attempts": 1, "hints": 0, "solved": True, "note": "Счётчик увеличивался."}
        first = self.change(author, "addEpisode", **common, group="start")["episodes"][-1]
        self.change(author, "addEpisode", **common, group="practice")
        period = {"from": "2026-11-22", "to": "2026-11-23"}
        decision = self.change(author, "addDecision", **period, episode=first["id"], kind="theory", version=1,
                               observation="Написал условие.", hypothesis="Пример помогает.",
                               plannedAction="Уточнить пример.", metric="first")["decisions"][-1]
        self.assertEqual(decision["action"], "Уточнить пример.")
        recorded = self.change(author, "recordEffect", **period, id=decision["id"], group="start",
                               version=2, result="Один тестовый эпизод.")["decisions"][-1]
        self.assertEqual(recorded["sample"], {"total": 1, "completed": 1, "first": 1, "hints": 0})
        self.assertEqual(self.request(manager, "/api/state")["decisions"][-1], recorded)

    def test_course_order_controls_the_student_progress(self):
        author = self.browser("methodist")
        student = self.browser("student")
        self.change(student, "markProgress", status=403, topic="loops", material="task")
        order = [{"id": "loops", "condition": "none"}, {"id": "variables", "condition": "theory"},
                 {"id": "conditions", "condition": "task"}, {"id": "lists", "condition": "none"},
                 {"id": "list_loops", "condition": "none"}]
        self.change(author, "saveSequence", revision=1, topics=order)
        before = self.request(student, "/api/state")["topics"]
        self.assertEqual([item["id"] for item in before], ["loops", "variables", "conditions", "lists", "list_loops"])
        self.assertEqual([item["available"] for item in before], [True, False, False, False, False])
        after = self.change(student, "markProgress", topic="loops", material="theory")["topics"]
        self.assertEqual([item["available"] for item in after], [True, True, False, False, False])
        self.assertEqual(before[1]["materials"], {})
        self.assertTrue(after[1]["materials"])

    def test_every_prerequisite_requires_theory_and_task_independently_of_order(self):
        author = self.browser("methodist")
        student = self.browser("student")
        order = [{"id": key, "condition": "none"} for key in ("lists", "variables", "conditions", "loops", "list_loops")]
        self.change(author, "saveSequence", revision=1, topics=order)
        self.change(student, "markProgress", status=403, topic="lists", material="theory")

        def topics():
            return {item["id"]: item for item in self.request(student, "/api/state")["topics"]}

        for key in ("variables", "conditions", "loops"):
            self.change(student, "markProgress", topic=key, material="task")
        self.assertFalse(topics()["lists"]["available"])
        self.change(student, "markProgress", topic="variables", material="theory")
        self.change(student, "markProgress", topic="conditions", material="theory")
        self.assertFalse(topics()["lists"]["available"])
        self.change(student, "markProgress", topic="loops", material="theory")
        self.assertTrue(topics()["lists"]["available"])
        self.assertFalse(topics()["list_loops"]["available"])
        self.change(student, "markProgress", topic="lists", material="theory")
        self.assertFalse(topics()["list_loops"]["available"])
        self.change(student, "markProgress", topic="lists", material="task")
        self.assertTrue(topics()["list_loops"]["available"])

    def test_a_cycle_with_the_previous_topic_is_rejected_atomically(self):
        author = self.browser("methodist")
        before = self.request(author, "/api/state")
        order = [{key: topic[key] for key in ("id", "condition", "prerequisites")} for topic in before["topics"]]
        order[1]["prerequisites"] = ["loops"]
        error = self.change(author, "saveSequence", status=400, revision=1, topics=order)
        self.assertIn("цикле", error["error"])
        self.assertEqual(self.request(author, "/api/state"), before)
        order[2]["condition"] = "none"
        saved = self.change(author, "saveSequence", revision=1, topics=order)
        self.assertEqual(saved["topics"][1]["prerequisites"], ["loops"])

    def test_migration_preserves_existing_drafts_versions_and_progress(self):
        def legacy(state):
            del state["topic_links_version"]
            state["topics"] = state["topics"][:3]
            for topic in state["topics"]:
                del topic["prerequisites"]
            state["progress"]["student"] = {"variables": ["task"]}
            state["topics"][0]["materials"]["theory"]["draft"] = {"text": "Мой черновик", "source": None}
            return state["topics"][0]["materials"]

        before = Store(self.database).run(legacy, write=True)
        Store(self.database)
        state = Store(self.database).run(lambda value: value)
        self.assertEqual(len(state["topics"]), 5)
        self.assertEqual(state["topics"][0]["materials"], before)
        self.assertEqual(state["progress"]["student"], {"variables": ["task"]})
        self.assertEqual(state["topics"][3]["prerequisites"], ["variables", "conditions", "loops"])
        self.assertEqual(state["sequence_revision"], 2)

    def test_create_topic_saves_position_and_dependencies_and_supports_first_publications(self):
        author = self.browser("methodist")
        student = self.browser("student")
        before = self.request(author, "/api/state")
        order = [{key: topic[key] for key in ("id", "condition", "prerequisites")} for topic in before["topics"]]
        created = self.change(author, "createTopic", title="  Строки  ", position=4,
                              prerequisites=["variables", "conditions"], topics=order, revision=1)
        topic = created["topics"][3]
        self.assertEqual(topic["title"], "Строки")
        self.assertEqual(topic["prerequisites"], ["variables", "conditions"])
        self.assertEqual(created["topics"][4]["prerequisites"], before["topics"][3]["prerequisites"])
        self.assertEqual(topic["materials"]["theory"]["versions"], [])
        key = topic["id"]

        for prerequisite in ("variables", "conditions"):
            self.change(student, "markProgress", topic=prerequisite, material="theory")
            self.change(student, "markProgress", topic=prerequisite, material="task")
        available = self.request(student, "/api/state")["topics"][3]
        self.assertTrue(available["available"])
        self.assertEqual(available["materials"], {"theory": None, "task": None})
        self.change(student, "markProgress", status=403, topic=key, material="theory")

        for kind in ("theory", "task"):
            self.change(author, "saveDraft", topic=key, material=kind, revision=1, text="Материал " + kind)
            draft_view = self.request(student, "/api/state")["topics"][3]
            self.assertIsNone(draft_view["materials"][kind])
            self.change(author, "publishDraft", topic=key, material=kind, revision=2)
            published = self.request(student, "/api/state")["topics"][3]["materials"][kind]
            self.assertEqual(published["number"], 1)
            if kind == "theory":
                self.change(student, "markProgress", status=403, topic=key, material="task")
            self.change(student, "markProgress", topic=key, material=kind)

    def test_invalid_topic_creation_does_not_change_sequence(self):
        author = self.browser("methodist")
        manager = self.browser("leader")
        before = self.request(author, "/api/state")
        order = [{key: topic[key] for key in ("id", "condition", "prerequisites")} for topic in before["topics"]]
        values = {"title": "Строки", "position": 2, "topics": order}
        self.change(manager, "createTopic", status=403, **values, prerequisites=[], revision=1)
        self.change(author, "createTopic", status=409, **values, prerequisites=[], revision=2)
        self.change(author, "createTopic", status=400, **values, prerequisites=["missing"], revision=1)
        cycle = self.change(author, "createTopic", status=400, **values, prerequisites=["conditions"], revision=1)
        self.assertIn("цикле", cycle["error"])
        self.assertEqual(self.request(author, "/api/state"), before)
        created = self.change(author, "createTopic", **values, prerequisites=["variables"], revision=1)
        student = self.browser("student")
        current = self.request(student, "/api/state")
        self.assertEqual(current["topics"][2]["id"], "conditions")
        self.assertEqual(current["topics"][2]["requirements"], [
            {"title": created["topics"][1]["title"], "condition": "task", "met": False},
        ])

    def attach_methodichka(self, browser, status=200, topic="variables", revision=0, filename="guide.md", body=None):
        if body is None:
            body = "# Имена\nИмя хранит ссылку на значение.\n\n# Присваивание\nЗнак = присваивает значение.\n".encode()
        return self.request(browser, "/api/lesson/source", {
            "topic": topic, "revision": revision, "filename": filename, "file": base64.b64encode(body).decode(),
        }, status)

    def test_lesson_discussion_approval_and_export_keep_an_exact_snapshot(self):
        methodist = self.browser("methodist")
        student = self.browser("student")
        leader = self.browser("leader")
        before = self.request(student, "/api/state")
        attached = self.attach_methodichka(methodist)["lesson_assistants"]["variables"]
        self.assertEqual(attached["source"]["sections"], ["Имена", "Присваивание"])
        self.assertNotIn("text", attached["source"])
        first = self.change(methodist, "lessonTalk", topic="variables", revision=1,
                            message="Возьми разделы 1 и 2.")["lesson_assistants"]["variables"]
        draft = first["draft"]
        self.assertEqual(len(draft["files"]), 6)
        self.assertEqual(draft["issues"], [])
        self.assertIn("Знак =", draft["files"]["konspekt-variables.md"])
        second = self.change(methodist, "lessonTalk", topic="variables", revision=2,
                             message="Убери раздел 2.")["lesson_assistants"]["variables"]
        self.assertNotIn("Знак =", second["draft"]["files"]["konspekt-variables.md"])
        self.change(methodist, "approveLesson", status=409, topic="variables", revision=2, digest=draft["digest"])
        approved_state = self.change(methodist, "approveLesson", topic="variables", revision=3,
                                     digest=second["draft"]["digest"])
        approved = approved_state["lesson_assistants"]["variables"]["approved"]
        self.assertEqual(approved["files"], second["draft"]["files"])
        self.assertEqual(self.request(methodist, "/api/state"), approved_state)
        self.assertEqual(self.request(student, "/api/state"), before)
        self.assertNotIn("lesson_assistants", self.request(leader, "/api/state"))
        export = "/api/lesson/export?topic=variables&digest=" + approved["digest"]
        self.request(student, export, status=403)
        self.request(leader, export, status=403)
        self.change(methodist, "lessonTalk", topic="variables", revision=4, message="Добавь раздел 2.")
        with methodist.open(self.url + export, timeout=5) as response:
            self.assertEqual(response.headers.get_content_type(), "application/zip")
            with ZipFile(BytesIO(response.read())) as archive:
                self.assertEqual({name: archive.read(name).decode() for name in archive.namelist()}, approved["files"])

    def test_lesson_source_accepts_docx_and_invalid_upload_keeps_the_draft(self):
        author = self.browser("methodist")
        memory = BytesIO()
        with ZipFile(memory, "w") as archive:
            archive.writestr("word/document.xml", """<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:body><w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Введение</w:t></w:r></w:p>
<w:p><w:r><w:t>Проверочный текст.</w:t></w:r></w:p></w:body></w:document>""")
        self.attach_methodichka(author, filename="source.docx", body=memory.getvalue())
        before = self.change(author, "lessonTalk", topic="variables", revision=1, message="Собери урок.")
        self.attach_methodichka(author, status=400, revision=2, filename="bad.docx", body=b"not a document")
        self.attach_methodichka(author, status=400, revision=2, filename="empty.md", body=b"# Heading only")
        self.assertEqual(self.request(author, "/api/state"), before)
        self.assertEqual(before["lesson_assistants"]["variables"]["source"]["sections"], ["Введение"])
        self.assertIn("Проверочный текст.", before["lesson_assistants"]["variables"]["draft"]["files"]["mikroteoria-variables.md"])
        code = "# Синтаксис\nТекст о циклах.\n\n```python\n# Comment\nprint(1)\n```\n".encode()
        self.attach_methodichka(author, topic="loops", body=code)
        current = self.request(author, "/api/state")["lesson_assistants"]
        self.assertEqual(current["variables"], before["lesson_assistants"]["variables"])
        self.assertEqual(current["loops"]["messages"], [])
        self.assertEqual(current["loops"]["source"]["sections"], ["Синтаксис"])
        draft = self.change(author, "lessonTalk", topic="loops", revision=1,
                            message="Собери урок.")["lesson_assistants"]["loops"]["draft"]
        self.assertEqual(draft["issues"], [])
        self.assertIn("```python\n# Comment\nprint(1)\n```", draft["files"]["konspekt-loops.md"])

    def upload_tasks(self, browser, files, status=200, topic="variables"):
        memory = BytesIO()
        with ZipFile(memory, "w") as archive:
            for name, content in files.items():
                archive.writestr(name, content)
        return self.request(browser, "/api/tasks/import", {
            "topic": topic, "filename": "tasks.zip", "file": base64.b64encode(memory.getvalue()).decode(),
        }, status)

    def task_files(self, task_id, folder="", starter="starter.cpp"):
        return {
            folder + "zadacha.md": (
                f"---\nkind: task\nid: {task_id}\nversion: v0-draft\ntask_type: write_from_scratch\n"
                f"starter: {starter}\n---\n# Задача: Эхо\n\n## Условие\nВыведи число.\n\n"
                "**Пример.** 5 → 5.\n\n# Решение\nЗакрытый заголовок.\n\n## Модель решения\nЗакрытая подсказка.\n"
            ),
            folder + starter: "int main() {}\n",
            folder + "tests/01.in": "1\n",
            folder + "tests/01.out": "",
            folder + "tests/02.in": "2\n",
            folder + "tests/02.out": "2\n",
            folder + "solution.cpp": "Author solution sample.\n",
        }

    def test_task_archive_preview_and_bank_keep_the_checked_files_private(self):
        methodist = self.browser("methodist")
        leader = self.browser("leader")
        student = self.browser("student")
        files = self.task_files("task-cpp-echo", "echo/")
        files.update(self.task_files("task-cpp-other", "other/", starter="broken.cpp"))
        del files["other/tests/02.out"]
        self.upload_tasks(leader, files, status=403)
        self.upload_tasks(student, files, status=403)
        state = self.upload_tasks(methodist, files)
        scan = state["task_imports"]["variables"]
        echo, other = scan["tasks"]
        self.assertEqual(echo["issues"], [])
        self.assertEqual(echo["id"], "task-cpp-echo")
        self.assertEqual(len(echo["pairs"]), 2)
        self.assertEqual(echo["starter"], "int main() {}\n")
        self.assertIn("5 → 5", echo["statement"])
        self.assertNotIn("Закрытая подсказка.", echo["statement"])
        self.assertNotIn("Закрытый заголовок.", echo["statement"])
        self.assertNotIn("files", echo)
        self.assertEqual(other["starter_name"], "broken.cpp")
        self.assertIn("tests/02.out", other["issues"][0])

        self.change(methodist, "saveBankTask", status=400, topic="variables", upload=scan["id"],
                    candidate=other["key"], category="easy")
        saved = self.change(methodist, "saveBankTask", topic="variables", upload=scan["id"],
                            candidate=echo["key"], category="easy")
        self.assertEqual(saved["task_bank"]["variables"][0]["category"], "easy")
        self.assertEqual(saved["task_imports"]["variables"]["tasks"], [other])
        self.assertEqual(saved, self.request(methodist, "/api/state"))
        for role in (leader, student):
            projected = self.request(role, "/api/state")
            self.assertNotIn("task_bank", projected)
            self.assertNotIn("task_imports", projected)
        stored = Store(self.database).run(lambda state: state["task_bank"]["variables"]["task-cpp-echo"]["files"])
        self.assertEqual(base64.b64decode(stored["tests/01.out"]), b"")
        self.assertEqual(base64.b64decode(stored["solution.cpp"]), b"Author solution sample.\n")

    def test_task_archive_conflicts_and_invalid_paths_leave_bank_consistent(self):
        methodist = self.browser("methodist")
        files = self.task_files("task-cpp-echo")
        first = self.upload_tasks(methodist, files)["task_imports"]["variables"]
        next_topic = self.upload_tasks(methodist, files, topic="loops")["task_imports"]["loops"]
        self.upload_tasks(methodist, {**files, "../unsafe.cpp": "unsafe"}, status=400)
        self.assertEqual(self.request(methodist, "/api/state")["task_imports"]["variables"], first)
        self.change(methodist, "saveBankTask", topic="variables", upload=first["id"],
                    candidate="zadacha.md", category="main")
        self.change(methodist, "saveBankTask", status=409, topic="loops", upload=next_topic["id"],
                    candidate="zadacha.md", category="main")
        conflict = self.upload_tasks(methodist, files, topic="loops")["task_imports"]["loops"]["tasks"][0]
        self.assertIn("уже есть в банке", conflict["issues"][0])
        duplicate = {**files, **self.task_files("task-cpp-duplicate", "one/"),
                     **self.task_files("task-cpp-duplicate", "two/")}
        staged = self.upload_tasks(methodist, duplicate)["task_imports"]["variables"]["tasks"]
        self.assertEqual(sum("повторяется в архиве" in " ".join(item["issues"]) for item in staged), 2)
        reserved = self.task_files("task-cpp-reference", starter="solution.cpp")
        reference = self.upload_tasks(methodist, reserved)["task_imports"]["variables"]["tasks"][0]
        self.assertIn("отдельным от эталона", reference["issues"][0])
        self.assertEqual(reference["starter"], "")
        custom = self.task_files("task-cpp-custom", starter="answer.cpp")
        custom["zadacha.md"] = custom["zadacha.md"].replace(
            "starter: answer.cpp\n", "starter: answer.cpp\nvalidator:\n  reference: answer.cpp\n",
        )
        result = self.upload_tasks(methodist, custom)["task_imports"]["variables"]["tasks"][0]
        self.assertIn("отдельным от эталона", result["issues"][0])
        self.assertEqual(result["starter"], "")


if __name__ == "__main__":
    unittest.main()
