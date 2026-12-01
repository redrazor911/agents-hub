"""Assemble and verify the six local lesson draft files."""

from datetime import date
import hashlib
from io import BytesIO
import json
import re
from zipfile import ZIP_DEFLATED, ZipFile


GLOSSARY = "Словарик новых слов"


def yaml_fields(mapping):
    return "\n".join(f"{key}: {json.dumps(value, ensure_ascii=False)}" for key, value in mapping.items()) + "\n"


def card(fields, body):
    return "---\n" + yaml_fields(fields) + "---\n\n" + body.strip() + "\n"


def names(topic_id):
    return {
        "competency": f"kompetentsiya-{topic_id}.md",
        "scenario": f"scenariy-{topic_id}.md",
        "notes": f"konspekt-{topic_id}.md",
        "theory": f"mikroteoria-{topic_id}.md",
        "marking": f"razmetka-{topic_id}.yaml",
        "cluster": "klaster-fragment.yaml",
    }


def clean_heading(value):
    return " ".join(re.sub(r'[#\[\]«»]', " ", value).split())[:86] or "Разбор"


def markdown_lines(value):
    fence = ""
    for line in value.splitlines():
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
        in_code = bool(fence or marker)
        if marker and not fence:
            fence = marker[1]
        elif marker and marker[1].startswith(fence) and not marker[2].strip():
            fence = ""
        yield line, in_code


def material_paragraphs(value):
    return "\n".join(
        line if in_code else re.sub(r"^\s*#{1,6}\s+(.+)$", r"**\1**", line)
        for line, in_code in markdown_lines(value)
    ).strip()


def assemble(topic, blocks):
    key = topic["id"]
    title = clean_heading(topic["title"])
    files = names(key)
    competency_id = f"comp-{key}"
    scenario_id = f"scen-{key}"
    common = {"level": "junior", "status": "draft-agent", "validated_by": None}
    nodes = range(2, len(blocks) + 2)
    sections = [(f"{node - 1}. {clean_heading(block['title'])}", block) for node, block in zip(nodes, blocks)]
    notes_body = "\n\n".join(f"## {heading}\n\n{material_paragraphs(block['text'])}" for heading, block in sections)
    scenario_nodes = [
        f"## Узел 1 · Вход в тему\n\n**Реплика.** Начнём разбор темы «{title}».\n"
        "**Признак прохождения.** Реплика доставлена."
    ]
    marking = [f"{scenario_id}:"]
    for node, (heading, block) in zip(nodes, sections):
        question = material_paragraphs(block["question"])
        criterion = " ".join(block["criterion"].split())
        scenario_nodes.append(
            f"## Узел {node} · {heading}\n\n**Тезис.** {material_paragraphs(block['text'])}\n\n"
            f"**Вопрос.** {question}\n\n**Признак прохождения.** {criterion}\n\n"
            f"**Показать.** Опорный конспект, раздел «{heading}».\n\n**Журнал.** Ответ самопроверки."
        )
        marking.append(
            f"  {node}:\n    yadro: {json.dumps([criterion], ensure_ascii=False)}\n    dozhim: []\n    otsev: []"
        )
    last = len(blocks) + 2
    scenario_nodes.append(
        f"## Узел {last} · Переход к практике\n\n**Реплика.** Перейдём к практике по теме.\n"
        "**Признак прохождения.** Реплика доставлена."
    )
    return {
        files["competency"]: card({
            "kind": "competency", "id": competency_id, "nazvanie_bazovoe": title, "version": "v0-draft",
            **common, "prerequisites": [], "material_refs": [files[x] for x in ("scenario", "notes", "theory")],
        }, f"# Компетенция: {title}\n\n## Критерии освоения\n\n" +
            "\n".join(f"- {' '.join(block['criterion'].split())}" for block in blocks)),
        files["scenario"]: card({
            "kind": "scenariy", "id": scenario_id, "competency": competency_id, "version": date.today().isoformat(),
            **common, "cards": [{"id": f"kon-{key}", "kind": "opornyj-konspekt"},
                                 {"id": f"mt-{key}#glossary", "kind": "slovarik"}],
            "nodes_total": last, "llm_nodes": len(blocks), "tasks_after": [],
        }, f"# Сценарий: {title}\n\n" + "\n\n".join(scenario_nodes)),
        files["notes"]: card({
            "kind": "konspekt", "id": f"kon-{key}", "competency": competency_id, **common,
            "role": "opornyj-konspekt", "pair_card": files["theory"] + "#" + GLOSSARY,
            "scenario": scenario_id, "shown_at_nodes": list(nodes),
        }, f"# Опорный конспект: {title}\n\n{notes_body}"),
        files["theory"]: card({
            "kind": "mikroteoriya", "id": f"mt-{key}", "competency": competency_id, **common,
            "voice": "agent", "glossary_section": GLOSSARY, "glossary_node_map": {}, "glossary_definitions": {},
        }, f"# Микротеория: {title}\n\n{notes_body}\n\n## {GLOSSARY}"),
        files["marking"]: "\n".join(marking) + "\n",
        files["cluster"]: yaml_fields({
            "kind": "cluster", "id": f"cluster-{key}", "level": "junior",
            "nazvanie_dlya_rebenka": title, "competencies": [competency_id], "tasks": [],
        }),
    }


def read_fields(text):
    if text.startswith("---\n"):
        text = text.split("---\n", 2)[1]
    return {key: json.loads(value) for line in text.splitlines() if line
            for key, value in [line.split(": ", 1)]}


def check_package(topic_id, files):
    expected = names(topic_id)
    if set(files) != set(expected.values()):
        return ["В комплекте должны быть шесть файлов учебной темы."]
    try:
        competency, scenario, notes, theory, cluster = [
            read_fields(files[expected[kind]]) for kind in ("competency", "scenario", "notes", "theory", "cluster")
        ]
        ids = {entry["id"] for entry in (competency, scenario, notes, theory, cluster)}
        scenario_body = "\n".join(line for line, in_code in markdown_lines(files[expected["scenario"]]) if not in_code)
        notes_body = "\n".join(line for line, in_code in markdown_lines(files[expected["notes"]]) if not in_code)
        notes_headers = re.findall(r"(?m)^## (.+)$", notes_body)
        shown = re.findall(r"(?m)^\*\*Показать\.\*\* Опорный конспект, раздел «([^»]+)»\.$", scenario_body)
        scenario_nodes = [int(n) for n in re.findall(r"(?m)^## Узел (\d+) ·", scenario_body)]
        marking = files[expected["marking"]]
        marked = [int(n) for n in re.findall(r"(?m)^  (\d+):$", marking)]
        criteria = re.findall(r"(?m)^\*\*Признак прохождения\.\*\* (.+)$", scenario_body)[1:-1]
        marked_criteria = [json.loads(value) for value in re.findall(r"(?m)^    yadro: (.+)$", marking)]
        checks = [
            (len(ids) == 5 and scenario["competency"] == notes["competency"] == theory["competency"] == competency["id"]
             and cluster["competencies"] == [competency["id"]] and notes["scenario"] == scenario["id"]
             and scenario["cards"] == [{"id": notes["id"], "kind": "opornyj-konspekt"},
                                        {"id": theory["id"] + "#glossary", "kind": "slovarik"}]
             and competency["material_refs"] == [expected[x] for x in ("scenario", "notes", "theory")],
             "Проверь ID и ссылки между карточками."),
            (shown == notes_headers and notes["pair_card"] == f"{expected['theory']}#{theory['glossary_section']}"
             and f"## {theory['glossary_section']}" in files[expected["theory"]].splitlines(),
             "Проверь ссылки на разделы конспекта и словарик."),
            (marking.startswith(scenario["id"] + ":\n") and marked == notes["shown_at_nodes"] == scenario_nodes[1:-1]
             and scenario_nodes == list(range(1, scenario["nodes_total"] + 1))
             and scenario["llm_nodes"] == len(marked) == len(shown)
             and marked_criteria == [[criterion] for criterion in criteria] and len(criteria) == len(marked)
             and all(marking.count(f"    {key}: ") == len(marked) for key in ("yadro", "dozhim", "otsev")),
             "Проверь номера узлов сценария и разметки."),
        ]
    except (AttributeError, KeyError, TypeError, ValueError):
        return ["Не удалось разобрать метаданные комплекта."]
    return [message for valid, message in checks if not valid]


def package_digest(files):
    return hashlib.sha256(json.dumps(files, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def package_zip(files):
    buffer = BytesIO()
    with ZipFile(buffer, "w", compression=ZIP_DEFLATED) as archive:
        for filename, content in files.items():
            archive.writestr(filename, content.encode())
    return buffer.getvalue()
