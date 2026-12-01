"""Read supported local lesson sources as text."""

import base64
import binascii
from io import BytesIO
from pathlib import PureWindowsPath
import re
import shutil
import subprocess
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile
from zlib import error as ZlibError

from .cabinet import CabinetError, require
from .lesson_package import markdown_lines


FILE_LIMIT = 2 * 1024 * 1024
TEXT_LIMIT = 60000
WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def read_docx(data):
    try:
        with ZipFile(BytesIO(data)) as archive:
            with archive.open("word/document.xml") as document:
                xml = document.read(FILE_LIMIT + 1)
        require(len(xml) <= FILE_LIMIT, "Текст DOCX слишком большой.")
        root = ElementTree.fromstring(xml)
    except (BadZipFile, KeyError, RuntimeError, ElementTree.ParseError, ZlibError):
        raise CabinetError("Не удалось прочитать документ Word.") from None
    lines = []
    for paragraph in root.iter(WORD_NS + "p"):
        body = "".join(node.text or "" for node in paragraph.iter(WORD_NS + "t")).strip()
        if not body:
            continue
        properties = paragraph.find(WORD_NS + "pPr")
        style = properties.find(WORD_NS + "pStyle") if properties is not None else None
        heading = style is not None and style.get(WORD_NS + "val", "").lower().startswith(("heading", "title"))
        lines.append(("## " if heading else "") + body)
    return "\n\n".join(lines)


def read_pdf(data):
    executable = shutil.which("pdftotext")
    require(executable, "Для PDF нужен pdftotext. Можно загрузить методичку в DOCX, TXT или MD.")
    try:
        result = subprocess.run(
            [executable, "-enc", "UTF-8", "-l", "31", "-", "-"],
            input=data, capture_output=True, timeout=12, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        require(result.returncode == 0, "Не удалось извлечь текст из PDF.")
        text = result.stdout.decode("utf-8")
    except (OSError, UnicodeError, subprocess.TimeoutExpired):
        raise CabinetError("Не удалось извлечь текст из PDF.") from None
    require(text.count("\f") <= 30, "Загрузи фрагмент PDF объёмом до 30 страниц.")
    return text.replace("\f", "\n\n")


def extract_source(values):
    name = values.get("filename")
    packed = values.get("file")
    require(isinstance(name, str) and isinstance(packed, str), "Выбери файл методички.")
    name = PureWindowsPath(name).name.strip()
    require(name and len(name) <= 160 and not re.search(r"[\x00-\x1f]", name), "Некорректное имя файла.")
    require(len(packed) <= ((FILE_LIMIT + 2) // 3) * 4, "Размер файла должен быть до 2 МБ.")
    try:
        data = base64.b64decode(packed, validate=True)
    except (ValueError, binascii.Error):
        raise CabinetError("Не удалось получить файл методички.") from None
    require(data and len(data) <= FILE_LIMIT, "Загрузи непустой файл размером до 2 МБ.")
    suffix = PureWindowsPath(name).suffix.lower()
    if suffix in (".txt", ".md"):
        try:
            text = data.decode("utf-8-sig")
        except UnicodeError:
            raise CabinetError("Текстовый файл должен быть в кодировке UTF-8.") from None
    elif suffix == ".docx":
        text = read_docx(data)
    elif suffix == ".pdf":
        text = read_pdf(data)
    else:
        raise CabinetError("Поддерживаются методички в TXT, MD, DOCX и текстовом PDF.")
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    require(bool(text) and "\0" not in text, "В файле не найден текст. Для скана PDF нужен распознанный текст.")
    require(len(text) <= TEXT_LIMIT, "Раздели методичку на фрагменты до 60 000 символов.")
    require(source_sections(text), "Добавь текст хотя бы в один раздел методички.")
    return {"name": name, "text": text}


def source_sections(text):
    sections = []
    title = ""
    lines = []
    for line, in_code in markdown_lines(text):
        heading = None if in_code else re.fullmatch(r"#{1,6}\s+(.+)", line.strip())
        if not in_code and not heading and 0 < len(line.strip()) <= 90 and line.rstrip().endswith(":"):
            heading = re.fullmatch(r"(.+):", line.strip())
        if heading:
            if any(line.strip() for line in lines):
                sections.append((title or "Введение", "\n".join(lines).strip()))
            title = heading[1].strip()
            lines = []
        else:
            lines.append(line)
    if any(line.strip() for line in lines):
        sections.append((title or "Текст методички", "\n".join(lines).strip()))
    if len(sections) == 1 and not title:
        paragraphs = []
        buffer = []
        for line, in_code in markdown_lines(text):
            if not line.strip() and not in_code and any(buffer):
                paragraphs.append("\n".join(buffer).strip())
                buffer = []
            else:
                buffer.append(line)
        if any(buffer):
            paragraphs.append("\n".join(buffer).strip())
        if len(paragraphs) > 1:
            sections = [(f"Фрагмент {index}", body) for index, body in enumerate(paragraphs, 1)]
    return sections
