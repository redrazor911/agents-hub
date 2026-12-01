"""Fictional curriculum and observations for the local cabinet."""


def demo_topics():
    descriptions = [
        ("variables", "Переменные", "none",
         "Переменная связывает имя со значением. Присваивание меняет значение, на которое указывает имя.",
         "Прочитай целое число x. Выведи x + 1.\nПример: 4 → 5."),
        ("conditions", "Условия", "task",
         "Ветвление if запускает блок при истинном условии. Блок else выполняется в остальных случаях.",
         "Прочитай целое число. Выведи POS, если оно положительное, иначе NONPOS.\nПример: 0 → NONPOS."),
        ("loops", "Цикл while", "task",
         "Цикл while повторяет действия по условию. Внутри цикла можно менять переменные, от которых оно зависит.",
         "Прочитай n. С помощью while выведи числа от 1 до n включительно.\nПример: 3 → 1 2 3."),
        ("lists", "Списки", "none",
         "Список хранит несколько значений по порядку. Индексация начинается с нуля.",
         "Прочитай три числа. Выведи первый и последний элементы списка.\nПример: 3 7 9 → 3 9."),
        ("list_loops", "Циклы со списками", "none",
         "Цикл может обходить элементы списка по очереди и накапливать результат.",
         "Прочитай три числа и найди наибольшее с помощью цикла.\nПример: 3 9 7 → 9."),
    ]
    prerequisites = {"lists": ["variables", "conditions", "loops"], "list_loops": ["loops", "lists"]}
    topics = []
    for key, title, condition, theory, task in descriptions:
        materials = {
            kind: {
                "draft": None,
                "revision": 1,
                "versions": [{"number": 1, "text": body, "date": "2026-11-10", "source": None}],
            }
            for kind, body in (("theory", theory), ("task", task))
        }
        topics.append({
            "id": key, "title": title, "condition": condition, "materials": materials,
            "prerequisites": prerequisites.get(key, []),
        })
    return topics


def upgrade(state):
    if state.get("topic_links_version") == 1:
        return False
    known = {topic["id"] for topic in state["topics"]}
    for topic in state["topics"]:
        topic.setdefault("prerequisites", [])
    added = [topic for topic in demo_topics()[3:] if topic["id"] not in known]
    state["topics"].extend(added)
    if added:
        state["sequence_revision"] += 1
    state["topic_links_version"] = 1
    return True


def seed():
    state = {
        "groups": {"start": "Старт", "practice": "Практика"},
        "access": {"methodist": True, "guest": False},
        "topics": demo_topics(),
        "episodes": [],
        "decisions": [],
        "progress": {},
        "sequence_revision": 1,
        "topic_links_version": 1,
    }

    cases = [
        ("variables", "start", 1, 0, True, "С первого раза увеличил значение на один."),
        ("variables", "practice", 2, 0, True, "В первой попытке вывел исходное значение."),
        ("conditions", "start", 1, 0, True, "Учёл ноль и отрицательные числа."),
        ("conditions", "practice", 2, 1, True, "После подсказки выделил случай с нулём."),
        ("loops", "start", 3, 2, False, "Счётчик не менялся внутри цикла. Пример с n = 3 дошёл до лимита времени."),
        ("loops", "start", 2, 1, True, "После подсказки добавил увеличение счётчика."),
        ("loops", "practice", 1, 0, True, "Корректно увеличивал счётчик и завершил цикл."),
        ("loops", "practice", 2, 0, True, "В первой попытке не включил последнее число."),
    ]
    for index, (topic, group, attempts, hints, solved, note) in enumerate(cases, 1):
        state["episodes"].append({
            "id": index, "topic": topic, "group": group, "material": "theory",
            "version": 1, "sequence_version": 1, "attempts": attempts, "hints": hints, "solved": solved,
            "date": "2026-11-18", "note": note,
        })
    state["decisions"].append({
        "id": 1, "episode": 5, "target": {"kind": "theory", "version": 1},
        "observation": "В группе «Старт» цикл не завершился, когда счётчик не менялся.",
        "hypothesis": "В теории не хватает примера, который показывает изменение счётчика и выход из цикла.",
        "action": "Добавить разбор условия и шага счётчика в тему «Цикл while».",
        "metric": "Доля решений с первой попытки",
        "group": "start", "from": "2026-11-19", "to": "", "result": "",
        "checked_version": None,
    })
    return state
