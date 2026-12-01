"""Operations and permissions for the fictional cabinet."""

from datetime import date
from graphlib import CycleError, TopologicalSorter
from uuid import uuid4


ACCOUNTS = {
    "leader": {"name": "Руководитель", "role": "leader"},
    "methodist": {"name": "Методист", "role": "methodist"},
    "guest": {"name": "Новый методист", "role": "methodist"},
    "student": {"name": "Ученик", "role": "student"},
}
KINDS = {"theory", "task"}
CONDITIONS = {"none", "theory", "task"}
METRICS = {"first": "Доля решений с первой попытки", "completed": "Доля решивших",
           "hints": "Среднее число подсказок"}


class CabinetError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def require(value, message, status=400):
    if not value:
        raise CabinetError(message, status)


def text(data, key, maximum=2000):
    value = data.get(key)
    require(isinstance(value, str) and 0 < len(value.strip()) <= maximum,
            f"Заполни поле «{key}» (до {maximum} символов).")
    return value.strip()


def integer(data, key, minimum, maximum=10000):
    value = data.get(key)
    require(type(value) is int and minimum <= value <= maximum,
            f"Поле «{key}» должно быть целым числом от {minimum} до {maximum}.")
    return value


def date_field(data, key):
    try:
        value = data[key]
        parsed = date.fromisoformat(value)
        require(parsed.isoformat() == value, "Укажи дату в формате ГГГГ-ММ-ДД.")
        return value
    except (KeyError, TypeError, ValueError):
        raise CabinetError("Укажи корректную дату.") from None


def choice(data, key, options):
    value = data.get(key)
    require(isinstance(value, str) and value in options, f"Недопустимый выбор в поле «{key}».")
    return value


def entry(items, key, message):
    for item in items:
        if item["id"] == key:
            return item
    raise CabinetError(message, 404)


def next_id(items):
    return max((item["id"] for item in items), default=0) + 1


def identity(state, account):
    if account is None:
        return None
    user = ACCOUNTS[account]
    allowed = user["role"] != "methodist" or state["access"][account]
    return {"id": account, **user, "allowed": allowed}


def authorize(state, account):
    user = identity(state, account)
    require(user is not None, "Войди под тестовой учётной записью.", 401)
    require(user["allowed"], "Руководитель должен выдать доступ к кабинету.", 403)
    return user["role"]


def topic_links(topics):
    links = {}
    for index, topic in enumerate(topics):
        requirements = {key: "full" for key in topic["prerequisites"]}
        if index and topic["condition"] != "none":
            requirements.setdefault(topics[index - 1]["id"], topic["condition"])
        links[topic["id"]] = requirements
    return links


def link_order(links):
    return TopologicalSorter(links).static_order()


def published_version(material):
    return material["versions"][-1] if material["versions"] else None


def student_topics(state, account):
    progress = state["progress"].get(account, {})
    topics = state["topics"]
    links = topic_links(topics)
    titles = {topic["id"]: topic["title"] for topic in topics}
    available = {}
    requirements = {}
    for key in link_order(links):
        requirements[key] = []
        for source, condition in links[key].items():
            needed = KINDS if condition == "full" else {condition}
            met = available[source] and needed.issubset(progress.get(source, []))
            requirements[key].append({"title": titles[source], "condition": condition, "met": met})
        available[key] = all(item["met"] for item in requirements[key])
    output = []
    for topic in topics:
        key = topic["id"]
        output.append({
            "id": key, "title": topic["title"], "condition": topic["condition"],
            "available": available[key], "progress": progress.get(key, []), "requirements": requirements[key],
            "materials": {key: published_version(material) for key, material in topic["materials"].items()}
            if available[key] else {},
        })
    return output


def cabinet_state(state, account):
    role = authorize(state, account)
    if role == "student":
        return {"topics": student_topics(state, account)}
    keys = ("topics", "groups", "episodes", "decisions", "sequence_revision")
    result = {key: state[key] for key in keys}
    if role == "leader":
        result["accounts"] = [
            {"id": key, "name": ACCOUNTS[key]["name"], "allowed": allowed}
            for key, allowed in state["access"].items()
        ]
    if role == "methodist":
        result["lesson_assistants"] = {
            key: {
                "source": {"name": value["source"]["name"], "sections": value["source"]["sections"]},
                "revision": value["revision"], "messages": value["messages"], "approved": value["approved"],
                "draft": {field: value["draft"][field] for field in ("files", "issues", "digest")}
                if value["draft"] else None,
            }
            for key, value in state.get("lesson_assistants", {}).items()
        }
        result["task_bank"] = {
            topic: [record["info"] for record in tasks.values()]
            for topic, tasks in state.get("task_bank", {}).items()
        }
        result["task_imports"] = {
            topic: {"id": upload["id"], "filename": upload["filename"],
                    "tasks": [record["info"] for record in upload["tasks"]]}
            for topic, upload in state.get("task_imports", {}).get(account, {}).items()
        }
    return result


def material_change(state, action, data):
    topic = entry(state["topics"], data.get("topic"), "Тема не найдена.")
    kind = choice(data, "material", KINDS)
    material = topic["materials"][kind]
    require(type(data.get("revision")) is int and data["revision"] == material["revision"],
            "Материал уже изменился. Обнови страницу и проверь последнюю редакцию.", 409)
    if action == "saveDraft":
        body = data.get("text")
        require(isinstance(body, str) and len(body) <= 16000, "Текст черновика слишком длинный.")
        material["draft"] = {"text": body, "source": None}
    elif action == "restoreVersion":
        number = integer(data, "version", 1)
        version = next((item for item in material["versions"] if item["number"] == number), None)
        require(version is not None, "Редакция не найдена.", 404)
        material["draft"] = {"text": version["text"], "source": number}
    else:
        draft = material["draft"]
        require(draft and draft["text"].strip(), "Сохрани непустой черновик перед публикацией.")
        current = published_version(material)
        material["versions"].append({
            "number": current["number"] + 1 if current else 1,
            "text": draft["text"], "source": draft["source"], "date": date.today().isoformat(),
        })
        material["draft"] = None
    material["revision"] += 1


def add_episode(state, data):
    topic = entry(state["topics"], data.get("topic"), "Тема не найдена.")
    kind = choice(data, "material", KINDS)
    current = published_version(topic["materials"][kind])
    require(current is not None, "Опубликуй редакцию материала, чтобы связать с ней эпизод.")
    version = integer(data, "version", 1, current["number"])
    solved = data.get("solved")
    require(type(solved) is bool, "Укажи исход эпизода.")
    state["episodes"].append({
        "id": next_id(state["episodes"]), "topic": topic["id"], "material": kind,
        "group": choice(data, "group", state["groups"]), "version": version,
        "sequence_version": state["sequence_revision"],
        "date": date_field(data, "date"), "attempts": integer(data, "attempts", 1, 100),
        "hints": integer(data, "hints", 0, 100), "solved": solved, "note": text(data, "note"),
    })


def add_decision(state, data):
    episode = entry(state["episodes"], integer(data, "episode", 1), "Эпизод не найден.")
    topic = entry(state["topics"], episode["topic"], "Тема не найдена.")
    kind = choice(data, "kind", KINDS | {"sequence"})
    current = None if kind == "sequence" else published_version(topic["materials"][kind])
    require(kind == "sequence" or current is not None, "У материала пока нет опубликованной редакции.")
    last = state["sequence_revision"] if kind == "sequence" else current["number"]
    start = date_field(data, "from")
    end = date_field(data, "to")
    require(start <= end, "Дата начала должна быть раньше даты окончания или совпадать с ней.")
    state["decisions"].append({
        "id": next_id(state["decisions"]), "episode": episode["id"],
        "target": {"kind": kind, "version": integer(data, "version", 1, last)},
        "observation": text(data, "observation"), "hypothesis": text(data, "hypothesis"),
        "action": text(data, "plannedAction"), "metric": METRICS[choice(data, "metric", METRICS)],
        "group": episode["group"], "from": start, "to": end, "result": "", "checked_version": None,
    })


def record_effect(state, data):
    decision = entry(state["decisions"], integer(data, "id", 1), "Решение не найдено.")
    episode = entry(state["episodes"], decision["episode"], "Эпизод не найден.")
    topic = entry(state["topics"], episode["topic"], "Тема не найдена.")
    kind = decision["target"]["kind"]
    last = state["sequence_revision"] if kind == "sequence" else topic["materials"][kind]["versions"][-1]["number"]
    version = integer(data, "version", 1, last)
    start = date_field(data, "from")
    end = date_field(data, "to")
    require(start <= end, "Дата начала должна быть раньше даты окончания или совпадать с ней.")
    group = choice(data, "group", state["groups"])
    sample = [
        item for item in state["episodes"]
        if item["topic"] == topic["id"] and item["group"] == group and start <= item["date"] <= end
        and (item["sequence_version"] == version if kind == "sequence"
             else (item["material"] == kind and item["version"] == version))
    ]
    decision.update({
        "group": group, "from": start, "to": end, "checked_version": version,
        "result": text(data, "result"), "sample": {
            "total": len(sample), "completed": sum(item["solved"] for item in sample),
            "first": sum(item["solved"] and item["attempts"] == 1 for item in sample),
            "hints": sum(item["hints"] for item in sample),
        },
    })


def save_sequence(state, data, new_topic=None):
    require(type(data.get("revision")) is int and data["revision"] == state["sequence_revision"],
            "Порядок уже изменился. Обнови страницу.", 409)
    order = data.get("topics")
    topics = state["topics"]
    require(isinstance(order, list) and len(order) == len(topics), "Нужны все темы программы.")
    if new_topic is not None:
        index = integer(data, "position", 1, len(topics) + 1) - 1
        order = [*order[:index], new_topic, *order[index:]]
        topics = [*topics, new_topic]
    remaining = {topic["id"]: topic for topic in topics}
    titles = {topic["id"]: topic["title"] for topic in topics}
    arranged = []
    for item in order:
        require(isinstance(item, dict), "Некорректная тема в порядке.")
        key = choice(item, "id", remaining)
        topic = dict(remaining.pop(key))
        topic["condition"] = choice(item, "condition", CONDITIONS)
        prerequisites = item.get("prerequisites", topic["prerequisites"])
        require(isinstance(prerequisites, list) and all(
            isinstance(source, str) and source in titles and source != key for source in prerequisites
        ), f"Для темы «{titles[key]}» выбери другие темы программы.")
        require(len(prerequisites) == len(set(prerequisites)), "Одна обязательная тема указана дважды.")
        topic["prerequisites"] = prerequisites
        arranged.append(topic)
    try:
        list(link_order(topic_links(arranged)))
    except CycleError as error:
        cycle = " → ".join(titles[topic_id] for topic_id in error.args[1])
        raise CabinetError(f"Убери один из переходов в цикле «{cycle}».") from None
    state["topics"] = arranged
    state["sequence_revision"] += 1


def create_topic(state, data):
    title = data.get("title")
    require(isinstance(title, str) and 0 < len(title.strip()) <= 100, "Введи название темы до 100 символов.")
    topic = {
        "id": uuid4().hex, "title": title.strip(), "condition": "none",
        "prerequisites": data.get("prerequisites"),
        "materials": {kind: {"draft": None, "revision": 1, "versions": []} for kind in ("theory", "task")},
    }
    save_sequence(state, data, new_topic=topic)


def mark_progress(state, account, data):
    topic = entry(student_topics(state, account), data.get("topic"), "Тема не найдена.")
    require(topic["available"], "Сначала выполни условие перехода.", 403)
    kind = choice(data, "material", KINDS)
    require(topic["materials"][kind] is not None, "Материал пока готовится.", 403)
    done = state["progress"].setdefault(account, {}).setdefault(topic["id"], [])
    if kind not in done:
        done.append(kind)


def change(state, account, data):
    role = authorize(state, account)
    action = data.get("action")
    if action == "setAccess":
        require(role == "leader", "Доступом управляет руководитель.", 403)
        key = choice(data, "account", state["access"])
        allowed = data.get("allowed")
        require(type(allowed) is bool, "Укажи новое состояние доступа.")
        state["access"][key] = allowed
    elif action == "markProgress":
        require(role == "student", "Отметка доступна в режиме ученика.", 403)
        mark_progress(state, account, data)
    else:
        require(role == "methodist", "Изменения доступны методисту.", 403)
        if action in ("saveDraft", "publishDraft", "restoreVersion"):
            material_change(state, action, data)
        elif action == "addEpisode":
            add_episode(state, data)
        elif action == "addDecision":
            add_decision(state, data)
        elif action == "recordEffect":
            record_effect(state, data)
        elif action == "saveSequence":
            save_sequence(state, data)
        elif action == "createTopic":
            create_topic(state, data)
        else:
            raise CabinetError("Операция не найдена.", 404)
    return cabinet_state(state, account)
