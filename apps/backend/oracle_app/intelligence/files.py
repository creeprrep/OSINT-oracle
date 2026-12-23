import csv
import hashlib
import io
import json
import re
import zipfile
from pathlib import PurePath

from PIL import Image, UnidentifiedImageError
from pydantic import JsonValue
from pypdf import PdfReader

from oracle_app.intelligence.registry import ModuleResult

MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_TEXT = 100_000


def check_archive(content: bytes):
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            entries = archive.infolist()
            if len(entries) > 2000 or sum(item.file_size for item in entries) > 30_000_000:
                raise ValueError("Архив превышает лимит распаковки")
            if any(
                item.flag_bits & 1
                or item.file_size > max(item.compress_size, 1) * 100
                or "vbaproject" in item.filename.lower()
                for item in entries
            ):
                raise ValueError(
                    "Зашифрованные файлы, макросы и архивы с высоким сжатием запрещены"
                )
    except zipfile.BadZipFile as error:
        raise ValueError("Некорректный архив документа") from error


def image_result(content: bytes, filename: str) -> ModuleResult:
    try:
        with Image.open(io.BytesIO(content)) as image:
            if image.format not in {"PNG", "JPEG", "WEBP", "GIF", "TIFF"}:
                raise ValueError("Поддерживаются PNG, JPEG, WEBP, GIF и TIFF")
            if image.width * image.height > 25_000_000:
                raise ValueError("Изображение превышает лимит пикселей")
            exif = image.getexif()
            metadata = {
                str(key): str(exif[key])[:200] for key in (271, 272, 274, 306) if key in exif
            }
            small = image.convert("L").resize((9, 8))
            pixels = list(small.getdata())
            bits = 0
            for row in range(8):
                for column in range(8):
                    bits = (bits << 1) | (pixels[row * 9 + column] > pixels[row * 9 + column + 1])
            findings = {
                "filename": filename,
                "format": image.format,
                "width": image.width,
                "height": image.height,
                "sha256": hashlib.sha256(content).hexdigest(),
                "dhash": f"{bits:016x}",
                "exif": metadata,
            }
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise ValueError("Не удалось прочитать изображение") from error
    return ModuleResult(
        summary="Технические характеристики изображения",
        findings=findings,
        limitations=["GPS и биометрические данные не извлекаются."],
    )


def document_result(content: bytes, filename: str) -> ModuleResult:
    suffix = PurePath(filename).suffix.lower()
    stream = io.BytesIO(content)
    text = ""
    metadata: dict[str, JsonValue] = {}
    if suffix in {".docx", ".xlsx", ".pptx"}:
        check_archive(content)
    try:
        if suffix == ".pdf":
            reader = PdfReader(stream)
            if reader.is_encrypted:
                raise ValueError("Зашифрованные PDF не поддерживаются")
            if len(reader.pages) > 100:
                raise ValueError("PDF превышает лимит 100 страниц")
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
            metadata["pages"] = len(reader.pages)
        elif suffix == ".docx":
            from docx import Document

            document = Document(stream)
            text = "\n".join(paragraph.text for paragraph in document.paragraphs)
            metadata["paragraphs"] = len(document.paragraphs)
        elif suffix == ".xlsx":
            from openpyxl import load_workbook

            workbook = load_workbook(stream, read_only=True, data_only=True, keep_links=False)
            try:
                lines = []
                for sheet in workbook:
                    for row in sheet.iter_rows(max_row=1000, max_col=50, values_only=True):
                        lines.append("\t".join(str(value or "") for value in row))
                        if sum(map(len, lines[-1:])) + len(lines) > MAX_TEXT:
                            break
                    if len(lines) >= 1000:
                        break
                text = "\n".join(lines)
                metadata["sheets"] = workbook.sheetnames
            finally:
                workbook.close()
        elif suffix == ".pptx":
            from pptx import Presentation

            slides = Presentation(stream)
            if len(slides.slides) > 100:
                raise ValueError("Презентация превышает лимит 100 слайдов")
            text = "\n".join(
                shape.text
                for slide in slides.slides
                for shape in slide.shapes
                if shape.has_text_frame
            )
            metadata["slides"] = len(slides.slides)
        elif suffix in {".txt", ".json", ".csv"}:
            text = content.decode("utf-8-sig")
            if suffix == ".json":
                json.loads(text)
            if suffix == ".csv":
                metadata["rows"] = sum(1 for _ in csv.reader(io.StringIO(text)))
        else:
            raise ValueError("Поддерживаются PDF, DOCX, XLSX, PPTX, TXT, JSON и CSV")
    except ValueError:
        raise
    except Exception as error:
        raise ValueError("Не удалось прочитать документ") from error
    indicators = list(
        dict.fromkeys(
            re.findall(r"https?://[^\s<>\"']+|\bCVE-\d{4}-\d{4,}\b", text, flags=re.IGNORECASE)
        )
    )[:200]
    return ModuleResult(
        summary="Текст и метаданные документа",
        findings={
            "filename": filename,
            "sha256": hashlib.sha256(content).hexdigest(),
            "metadata": metadata,
            "text": text[:MAX_TEXT],
            "truncated": len(text) > MAX_TEXT,
            "indicators": indicators,
        },
        limitations=["Встроенный код и макросы не выполняются."],
    )
