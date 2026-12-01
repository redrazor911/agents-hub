"""Validate and stage authored programming tasks in the local topic bank."""

import base64
from collections import Counter
from datetime import date
from io import BytesIO
from pathlib import PurePosixPath, PureWindowsPath
import re
import stat
from uuid import uuid4
from zipfile import BadZipFile, ZipFile
from zlib import error as ZlibError

import yaml

from .cabinet import CabinetError, authorize, cabinet_state, choice, entry, require
from .lesson_package import markdown_lines


ZIP_LIMIT = 4 * 1024 * 1024
UNPACKED_LIMIT = 12 * 1024 * 1024
TEXT_LIMIT = 128 * 1024
CATEGORIES = {"main", "easy", "hard"}
PREVIEW_SECTIONS = {"условие", "формат ввода", "формат вывода", "ограничения", "пример", "примеры"}


def methodist_topic(state, account, data):
    require(authorize(state, account) == "methodist", "Банк задач доступен методисту.", 403)
    return entry(state["topics"], data.get("topic"), "Тема не найдена.")


def safe_path(name):
    return bool(name) and all(part not in ("", ".", "..") for part in name.split("/")) and not re.search(
        r"[\\:\x00-\x1f]", name
    )


def unpack(encoded):
    require(isinstance(encoded, str) and len(encoded) <= ((ZIP_LIMIT + 2) // 3) * 4,
            "Загрузи ZIP объёмом до 4 МБ.")
    try:
        raw = base64.b64decode(encoded, validate=True)
        require(raw and len(raw) <= ZIP_LIMIT, "Загрузи ZIP объёмом до 4 МБ.")
        with ZipFile(BytesIO(raw)) as archive:
            entries = archive.infolist()
            require(len(entries) <= 2048 and sum(item.file_size for item in entries) <= UNPACKED_LIMIT,
                    "В ZIP слишком много файлов или больше 12 МБ после распаковки.")
            files = {}
            seen = set()
            for item in entries:
                name = item.filename[:-1] if item.is_dir() else item.filename
                require(len(name) <= 240 and item.orig_filename == item.filename and safe_path(name)
                        and not stat.S_ISLNK(item.external_attr >> 16),
                        "В ZIP найден недопустимый путь или ссылка на файл.")
                key = name.casefold()
                require(key not in seen, f"В ZIP повторяется путь «{name}».")
                seen.add(key)
                if not item.is_dir():
                    files[name] = archive.read(item)
    except (BadZipFile, RuntimeError, NotImplementedError, OSError, ValueError, ZlibError):
        raise CabinetError("Не удалось прочитать ZIP. Выбери обычный архив без пароля.") from None
    return files


def decode_text(files, path, issues):
    if path not in files:
        issues.append(f"Отсутствует «{path}».")
        return ""
    if len(files[path]) > TEXT_LIMIT:
        issues.append(f"Файл «{path}» превышает 128 КБ.")
        return ""
    try:
        value = files[path].decode("utf-8-sig")
    except UnicodeError:
        value = ""
    if not value.strip() or "\0" in value:
        issues.append(f"Файл «{path}» должен содержать непустой текст UTF-8.")
        return ""
    return value.replace("\r\n", "\n").replace("\r", "\n")


def card_fields(front):
    for token in yaml.scan(front):
        if isinstance(token, (yaml.tokens.AnchorToken, yaml.tokens.AliasToken, yaml.tokens.TagToken)):
            raise ValueError("Unsupported YAML directive")
    root = yaml.compose(front, Loader=yaml.SafeLoader)
    if not isinstance(root, yaml.MappingNode):
        raise ValueError("Expected YAML mapping")
    result = {}
    for key, value in root.value:
        if not isinstance(key, yaml.ScalarNode) or key.value in result:
            raise ValueError("Invalid or duplicate key")
        result[key.value] = value
    return result


def extract_preview(body):
    title = ""
    section = ""
    content = []
    has_statement = False
    for line, in_code in markdown_lines(body):
        if not in_code and re.match(r"^#\s+", line):
            if not title:
                title = re.sub(r"^Задача\s*:\s*", "", line[1:].strip(), flags=re.IGNORECASE)
            section = ""
        heading = re.fullmatch(r"##\s+(.+?)\s*#*\s*", line) if not in_code else None
        if heading:
            section = heading[1].casefold()
        if section in PREVIEW_SECTIONS:
            content.append(line)
        if section == "условие" and not heading and line.strip():
            has_statement = True
    return title, "\n".join(content).strip(), has_statement


def read_card(body, issues):
    match = re.match(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)(.*)\Z", body, re.DOTALL)
    if not match:
        issues.append("В «zadacha.md» нужен блок YAML между строками ---.")
        return {}, ""
    try:
        fields = card_fields(match[1])
    except (yaml.YAMLError, ValueError, RecursionError):
        issues.append("В «zadacha.md» не удалось разобрать поля YAML. Проверь синтаксис и повторяющиеся ключи.")
        return {}, match[2]
    result = {}
    for key in ("id", "kind", "version", "task_type", "starter"):
        node = fields.get(key)
        if isinstance(node, yaml.ScalarNode) and node.tag != "tag:yaml.org,2002:null" and node.value.strip():
            result[key] = node.value.strip()
        else:
            issues.append(f"В YAML карточки отсутствует значение «{key}».")
    if "kind" in result and result["kind"] != "task":
        issues.append("Поле «kind» в карточке задачи должно быть task.")
    if "id" in result and not re.fullmatch(r"task-[a-z0-9][a-z0-9_-]{0,110}", result["id"]):
        issues.append("Поле «id» должно содержать устойчивый идентификатор вида task-cpp-example.")
    validator = fields.get("validator")
    reference = next((value for key, value in validator.value if isinstance(key, yaml.ScalarNode)
                      and key.value == "reference"), None) if isinstance(validator, yaml.MappingNode) else None
    result["author_paths"] = {
        node.value.strip().casefold() for node in (fields.get("solution"), reference)
        if isinstance(node, yaml.ScalarNode)
    }
    return result, match[2]


def test_pairs(files, issues):
    test_files = {}
    for path in files:
        item = PurePosixPath(path)
        if item.parent.as_posix() == "tests" and item.suffix in (".in", ".out"):
            test_files.setdefault(item.stem, {})[item.suffix] = path
    if not test_files:
        issues.append("В папке «tests» нужна хотя бы одна пара файлов .in и .out.")
    results = []
    for stem, pair in sorted(test_files.items()):
        if len(pair) == 2:
            results.append({"input": pair[".in"], "output": pair[".out"]})
        else:
            missing = ".out" if ".in" in pair else ".in"
            issues.append(f"Отсутствует парный файл «tests/{stem}{missing}».")
    return results


def scan_task(files, card_path):
    folder = card_path[:-len("zadacha.md")]
    content = {path[len(folder):]: value for path, value in files.items() if path.startswith(folder)}
    issues = []
    metadata, body = read_card(decode_text(content, "zadacha.md", issues), issues)
    title, statement, found_statement = extract_preview(body)
    if not found_statement:
        issues.append("В «zadacha.md» нужен непустой раздел «Условие».")
    starter = metadata.get("starter", "")
    starter_text = ""
    if starter:
        if (PurePosixPath(starter).name.casefold() in ("solution.cpp", "naive.cpp")
                or starter.casefold() in metadata["author_paths"]):
            issues.append("Стартовый файл должен быть отдельным от эталона и валидатора.")
        elif safe_path(starter) and PurePosixPath(starter).suffix.lower() in (".cpp", ".cc", ".cxx"):
            starter_text = decode_text(content, starter, issues)
        else:
            issues.append("В поле «starter» укажи путь к файлу C++ внутри папки задачи.")
    pairs = test_pairs(content, issues)
    info = {
        "key": card_path, "id": metadata.get("id", ""), "title": title or metadata.get("id") or card_path,
        "version": metadata.get("version", ""), "task_type": metadata.get("task_type", ""),
        "starter_name": starter, "starter": starter_text, "statement": statement, "pairs": pairs, "issues": issues,
    }
    return {"info": info, "files": content}


def existing_ids(state):
    return {task_id for tasks in state.get("task_bank", {}).values() for task_id in tasks}


def scan_upload(data):
    name = data.get("filename")
    require(isinstance(name, str), "Выбери ZIP с комплектом задачи.")
    name = PureWindowsPath(name).name.strip()
    require(0 < len(name) <= 160 and name.lower().endswith(".zip") and not re.search(r"[\x00-\x1f]", name),
            "Выбери файл с расширением .zip.")
    files = unpack(data.get("file"))
    cards = sorted(path for path in files if PurePosixPath(path).name == "zadacha.md")
    require(cards, "В ZIP не найден файл «zadacha.md».")
    require(len(cards) <= 24, "Загрузи до 24 задач в одном архиве.")
    records = [scan_task(files, path) for path in cards]
    counts = Counter(record["info"]["id"] for record in records if record["info"]["id"])
    for record in records:
        info = record["info"]
        if counts[info["id"]] > 1:
            info["issues"].append(f"ID «{info['id']}» повторяется в архиве.")
        if not info["issues"]:
            names = {"zadacha.md", info["starter_name"], "solution.cpp", "naive.cpp"}
            names.update(pair[key] for pair in info["pairs"] for key in ("input", "output"))
            record["files"] = {
                path: base64.b64encode(content).decode("ascii")
                for path, content in record["files"].items() if path in names
            }
        else:
            record["files"] = {}
    return {"id": uuid4().hex, "filename": name, "tasks": records}


def stage_upload(state, account, data, upload):
    topic = methodist_topic(state, account, data)
    used = existing_ids(state)
    for record in upload["tasks"]:
        info = record["info"]
        if info["id"] in used:
            info["issues"].append(f"Задача с ID «{info['id']}» уже есть в банке.")
            record["files"] = {}
    state.setdefault("task_imports", {}).setdefault(account, {})[topic["id"]] = upload
    return cabinet_state(state, account)


def save_task(state, account, data):
    topic = methodist_topic(state, account, data)
    upload = state.get("task_imports", {}).get(account, {}).get(topic["id"])
    require(upload and upload["id"] == data.get("upload"), "Открой актуальную проверку архива.", 409)
    record = next((item for item in upload["tasks"] if item["info"]["key"] == data.get("candidate")), None)
    require(record is not None, "Задача не найдена в проверенном архиве.", 404)
    info = record["info"]
    require(not info["issues"] and record["files"], "Исправь ошибки комплекта и загрузи архив повторно.")
    require(info["id"] not in existing_ids(state), f"Задача с ID «{info['id']}» уже есть в банке.", 409)
    category = choice(data, "category", CATEGORIES)
    tasks = state.setdefault("task_bank", {}).setdefault(topic["id"], {})
    tasks[info["id"]] = {
        "info": {**info, "category": category, "source": upload["filename"], "date": date.today().isoformat()},
        "files": record["files"],
    }
    upload["tasks"].remove(record)
    return cabinet_state(state, account)
