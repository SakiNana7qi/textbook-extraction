from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Any

from .config import TEXTBOOK_DIR, UPLOAD_DIR, settings
from .store import store


SUPPORTED_EXTENSIONS = {".pdf", ".md", ".txt", ".docx"}


def file_id(path: Path) -> str:
    return "book_" + uuid.uuid5(uuid.NAMESPACE_URL, str(path.resolve())).hex[:10]


def register_existing_textbooks() -> list[dict[str, Any]]:
    for folder in (TEXTBOOK_DIR, UPLOAD_DIR):
        if not folder.exists():
            continue
        for path in folder.iterdir():
            if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS:
                tid = file_id(path)
                store.data["textbooks"].setdefault(
                    tid,
                    {
                        "textbook_id": tid,
                        "filename": path.name,
                        "path": str(path),
                        "format": path.suffix.lower().lstrip("."),
                        "size": path.stat().st_size,
                        "status": "pending",
                        "title": path.stem,
                        "total_pages": 0,
                        "total_chars": 0,
                        "chapters": [],
                        "error": "",
                    },
                )
    store.save()
    return list(store.data["textbooks"].values())


def parse_textbook(textbook_id: str, max_pages: int | None = None) -> dict[str, Any]:
    book = store.data["textbooks"].get(textbook_id)
    if not book:
        raise KeyError("Textbook not found")

    path = Path(book["path"])
    max_pages = max_pages or settings.max_parse_pages
    book["status"] = "parsing"
    book["error"] = ""
    store.save()
    try:
        if path.suffix.lower() == ".pdf":
            parsed = parse_pdf(path, max_pages)
        elif path.suffix.lower() in {".txt", ".md"}:
            parsed = parse_plain_text(path)
        elif path.suffix.lower() == ".docx":
            parsed = parse_docx(path)
        else:
            raise ValueError(f"Unsupported file type: {path.suffix}")
        book.update(parsed)
        book["status"] = "done"
    except Exception as exc:
        book["status"] = "failed"
        book["error"] = str(exc)
        store.save()
        raise
    store.save()
    return book


def parse_pdf(path: Path, max_pages: int) -> dict[str, Any]:
    try:
        import fitz
    except ImportError as exc:
        raise RuntimeError("PyMuPDF is required for PDF parsing. Install requirements.txt") from exc

    chapters: list[dict[str, Any]] = []
    current = None
    total_chars = 0
    with fitz.open(path) as doc:
        page_count = min(len(doc), max_pages)
        for page_index in range(page_count):
            page = doc.load_page(page_index)
            text = clean_page_text(page.get_text("text"))
            if not text:
                continue
            title = detect_chapter_title(text)
            if title or current is None:
                if current:
                    current["char_count"] = len(current["content"])
                    chapters.append(current)
                current = {
                    "chapter_id": f"ch_{len(chapters) + 1:03d}",
                    "title": title or f"第 {len(chapters) + 1} 部分",
                    "page_start": page_index + 1,
                    "page_end": page_index + 1,
                    "content": text,
                    "char_count": len(text),
                }
            else:
                current["page_end"] = page_index + 1
                current["content"] += "\n" + text
            total_chars += len(text)
        if current:
            current["char_count"] = len(current["content"])
            chapters.append(current)
        return {
            "title": path.stem,
            "total_pages": len(doc),
            "parsed_pages": page_count,
            "total_chars": total_chars,
            "chapters": chapters,
        }


def parse_plain_text(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    chapters = split_text_into_chapters(path.stem, text)
    return {
        "title": path.stem,
        "total_pages": 1,
        "parsed_pages": 1,
        "total_chars": len(text),
        "chapters": chapters,
    }


def parse_docx(path: Path) -> dict[str, Any]:
    try:
        from docx import Document
    except ImportError as exc:
        raise RuntimeError("python-docx is required for DOCX parsing. Install requirements.txt") from exc
    document = Document(path)
    text = "\n".join(p.text for p in document.paragraphs if p.text.strip())
    chapters = split_text_into_chapters(path.stem, text)
    return {
        "title": path.stem,
        "total_pages": 1,
        "parsed_pages": 1,
        "total_chars": len(text),
        "chapters": chapters,
    }


def split_text_into_chapters(title: str, text: str) -> list[dict[str, Any]]:
    blocks = re.split(r"\n(?=(第[一二三四五六七八九十百\d]+[章节篇]|#{1,3}\s+))", text)
    chunks = [block.strip("# \n") for block in blocks if block.strip()]
    if len(chunks) < 2:
        chunks = [text[i : i + 6000] for i in range(0, len(text), 6000)] or [""]
    chapters = []
    for index, content in enumerate(chunks, start=1):
        first_line = content.splitlines()[0][:80] if content else title
        chapters.append(
            {
                "chapter_id": f"ch_{index:03d}",
                "title": first_line,
                "page_start": index,
                "page_end": index,
                "content": content,
                "char_count": len(content),
            }
        )
    return chapters


def detect_chapter_title(text: str) -> str | None:
    for line in text.splitlines()[:8]:
        normalized = line.strip()
        if re.match(r"^(第[一二三四五六七八九十百\d]+[章节篇]|Chapter\s+\d+|[0-9]+\s*[.、]\s*)", normalized, re.I):
            return normalized[:80]
    return None


def clean_page_text(text: str) -> str:
    lines = []
    for line in text.splitlines():
        stripped = re.sub(r"\s+", " ", line).strip()
        if not stripped:
            continue
        if re.fullmatch(r"\d{1,4}", stripped):
            continue
        if len(stripped) <= 2:
            continue
        lines.append(stripped)
    return "\n".join(lines)
