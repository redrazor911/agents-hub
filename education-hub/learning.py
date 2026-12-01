import re
import sqlite3
from contextlib import contextmanager
from uuid import uuid4

from school_data import SCHOOLS


class Rejected(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def require(condition, status, message):
    if not condition:
        raise Rejected(status, message)


def field(data, key, limit):
    value = data.get(key)
    require(isinstance(value, str) and 0 < len(value.strip()) <= limit
            and "\0" not in value and not re.search(r"[\ud800-\udfff]", value),
            400, "Проверьте обязательные поля и длину текста.")
    return value.strip()


def match(expected, received):
    require(expected == received, 409, "Данные изменились. Обновите страницу и повторите действие.")


SCHEMA = """
CREATE TABLE IF NOT EXISTS sources (
    school TEXT PRIMARY KEY, id TEXT UNIQUE NOT NULL, name TEXT NOT NULL, contents TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS drafts (
    school TEXT PRIMARY KEY, id TEXT UNIQUE NOT NULL, title TEXT NOT NULL, theory TEXT NOT NULL,
    source_name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS lessons (
    id TEXT PRIMARY KEY, school TEXT NOT NULL, revision INTEGER NOT NULL,
    title TEXT NOT NULL, theory TEXT NOT NULL, source_name TEXT NOT NULL,
    UNIQUE (school, revision)
);
CREATE TABLE IF NOT EXISTS assignments (
    id TEXT PRIMARY KEY, school TEXT NOT NULL, lesson_id TEXT UNIQUE NOT NULL REFERENCES lessons(id)
);
CREATE TABLE IF NOT EXISTS attempts (
    id INTEGER PRIMARY KEY, assignment_id TEXT NOT NULL REFERENCES assignments(id),
    learner TEXT NOT NULL, answer TEXT NOT NULL, balanced INTEGER NOT NULL,
    solved INTEGER NOT NULL, feedback TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS attempts_session ON attempts (assignment_id, learner, id);
"""


class Learning:
    def __init__(self, path):
        self.path = path
        with self.connect() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def connect(self, write=False):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            with db:
                yield db
        finally:
            db.close()

    def source(self, db, school):
        return db.execute("SELECT id, name, contents FROM sources WHERE school = ?", (school,)).fetchone()

    def draft(self, db, school):
        return db.execute(
            "SELECT id, title, theory, source_name AS sourceName FROM drafts WHERE school = ?", (school,)
        ).fetchone()

    def lesson(self, db, school):
        return db.execute(
            "SELECT id, revision, title, theory, source_name AS sourceName FROM lessons "
            "WHERE school = ? ORDER BY revision DESC LIMIT 1", (school,)
        ).fetchone()

    def assignment(self, db, school):
        return db.execute(
            "SELECT assignments.id, lesson_id AS lessonId, revision, title, theory, source_name AS sourceName "
            "FROM assignments JOIN lessons ON lesson_id = lessons.id AND assignments.school = lessons.school "
            "WHERE assignments.school = ? ORDER BY revision DESC LIMIT 1", (school,)
        ).fetchone()

    def progress(self, db, assigned, learner):
        attempts = db.execute(
            "SELECT balanced, solved, feedback FROM attempts "
            "WHERE assignment_id = ? AND learner = ? ORDER BY id DESC", (assigned["id"], learner)
        ).fetchall()
        last = dict(attempts[0]) if attempts else {"balanced": False, "solved": False, "feedback": ""}
        return {**last, "attempts": len(attempts)}

    def state(self, db, identity):
        school, role, username = identity
        profile = SCHOOLS[school]
        result = {"role": role, "username": username, "school": {
            key: profile[key] for key in ("name", "group", "formula", "value", "choices")
        }}
        if role == "methodist":
            for key, lookup in (("source", self.source), ("draft", self.draft), ("lesson", self.lesson)):
                row = lookup(db, school)
                result[key] = dict(row) if row else None
            return result
        assigned = self.assignment(db, school)
        if role == "teacher":
            lesson = self.lesson(db, school)
            result["lesson"] = dict(lesson) if lesson else None
        result["assigned"] = dict(assigned) if assigned else None
        if assigned:
            learner = username if role == "student" else f"{school}-student"
            result.update(self.progress(db, assigned, learner))
            result["feedbackSource"] = (
                profile["sourceName"] if assigned["sourceName"] == profile["sourceName"]
                and assigned["theory"] == profile["rule"] else None
            )
        return result

    def save_source(self, db, school, data):
        profile = SCHOOLS[school]
        if data.get("sample") is True:
            name, contents = profile["sourceName"], profile["rule"]
        else:
            name = field(data, "name", 255)
            require(name.lower().endswith((".txt", ".md")), 400, "Поддерживаются файлы TXT и Markdown.")
            contents = field(data, "contents", 12000)
        db.execute(
            "INSERT INTO sources VALUES (?, ?, ?, ?) ON CONFLICT(school) DO UPDATE "
            "SET id = excluded.id, name = excluded.name, contents = excluded.contents",
            (school, uuid4().hex, name, contents)
        )

    def create_draft(self, db, school, data):
        previous = self.draft(db, school)
        match(previous["id"] if previous else None, data.get("draftId"))
        source = self.source(db, school)
        if data.get("fromLesson") is True:
            lesson = self.lesson(db, school)
            require(lesson is not None, 409, "Сначала опубликуйте урок.")
            match(lesson["id"], data.get("lessonId"))
            title, theory, source_name = lesson["title"], lesson["theory"], lesson["sourceName"]
        else:
            require(source is not None, 409, "Сначала загрузите материал.")
            match(source["id"], data.get("sourceId"))
            title, theory, source_name = "Линейные уравнения", source["contents"], source["name"]
        db.execute(
            "INSERT INTO drafts VALUES (?, ?, ?, ?, ?) ON CONFLICT(school) DO UPDATE "
            "SET id = excluded.id, title = excluded.title, theory = excluded.theory, source_name = excluded.source_name",
            (school, uuid4().hex, title, theory, source_name)
        )

    def save_draft(self, db, school, data, publish):
        draft = self.draft(db, school)
        require(draft is not None, 409, "Сначала создайте черновик.")
        match(draft["id"], data.get("draftId"))
        title, theory = field(data, "title", 100), field(data, "theory", 12000)
        if publish:
            latest = self.lesson(db, school)
            revision = latest["revision"] + 1 if latest else 1
            db.execute("INSERT INTO lessons VALUES (?, ?, ?, ?, ?, ?)",
                       (uuid4().hex, school, revision, title, theory, draft["sourceName"]))
            db.execute("DELETE FROM drafts WHERE school = ?", (school,))
        else:
            db.execute("UPDATE drafts SET id = ?, title = ?, theory = ? WHERE school = ?",
                       (uuid4().hex, title, theory, school))

    def assign(self, db, school, data):
        lesson = self.lesson(db, school)
        require(lesson is not None, 409, "Сначала опубликуйте урок.")
        match(lesson["id"], data.get("lessonId"))
        db.execute("INSERT INTO assignments VALUES (?, ?, ?) ON CONFLICT(lesson_id) DO NOTHING",
                   (uuid4().hex, school, lesson["id"]))

    def attempt(self, db, school, learner, data):
        assignment = self.assignment(db, school)
        require(assignment is not None, 409, "Урок пока не назначен.")
        match(assignment["id"], data.get("assignmentId"))
        progress = self.progress(db, assignment, learner)
        match(progress["attempts"], data.get("attempts"))
        require(not progress["solved"], 409, "Задача уже решена.")
        answer = field(data, "answer", 12)
        profile = SCHOOLS[school]
        if progress["balanced"]:
            balanced = True
            solved = bool(re.fullmatch(r"\+?0*" + str(profile["answer"]) + r"(?:[.,]0+)?", answer))
            feedback = "" if solved else "Подели обе части полученного уравнения на коэффициент при неизвестном."
        else:
            require(answer in ("0", "1", "2"), 400, "Выберите один из предложенных шагов.")
            balanced, solved = answer == "1", False
            value = profile["value"]
            feedback = {
                "0": f"Ты вычел {value} только слева. Выполни то же действие справа, чтобы сохранить равенство.",
                "1": "Равенство сохранилось. Теперь найди неизвестное.",
                "2": f"Справа число увеличилось. Из обеих частей нужно вычесть {value}.",
            }[answer]
        db.execute(
            "INSERT INTO attempts (assignment_id, learner, answer, balanced, solved, feedback) VALUES (?, ?, ?, ?, ?, ?)",
            (assignment["id"], learner, answer, balanced, solved, feedback)
        )

    def mutate(self, db, identity, action, data):
        school, role, username = identity
        handlers = {
            "source": ("methodist", lambda: self.save_source(db, school, data)),
            "draft": ("methodist", lambda: self.create_draft(db, school, data)),
            "save": ("methodist", lambda: self.save_draft(db, school, data, publish=False)),
            "publish": ("methodist", lambda: self.save_draft(db, school, data, publish=True)),
            "assign": ("teacher", lambda: self.assign(db, school, data)),
            "attempt": ("student", lambda: self.attempt(db, school, username, data)),
        }
        require(action in handlers, 404, "Действие не найдено.")
        allowed, handler = handlers[action]
        require(role == allowed, 403, "Эта роль не может выполнить действие.")
        handler()
        return self.state(db, identity)
