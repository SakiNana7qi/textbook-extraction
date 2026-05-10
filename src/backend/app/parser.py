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

    with fitz.open(path) as doc:
        page_count = min(len(doc), max_pages)
        page_texts = [clean_page_text(doc.load_page(page_index).get_text("text")) for page_index in range(page_count)]
        total_chars = sum(len(text) for text in page_texts)
        chapters = chapters_from_toc(doc, page_texts, max_pages)
        if not chapters:
            chapters = chapters_from_visual_titles(doc, page_texts)
        if not chapters:
            chapters = fallback_chapters_from_pages(page_texts)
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
    blocks = re.split(r"\n(?=(第[一二三四五六七八九十百千万\d]+[篇章节部编]|#{1,3}\s+|绪论|总论|附录|参考文献))", text)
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
        normalized = normalize_title(line)
        if is_chapter_title(normalized):
            return normalized[:80]
    return None


def chapters_from_toc(doc: Any, page_texts: list[str], max_pages: int) -> list[dict[str, Any]]:
    toc = doc.get_toc(simple=True)
    if not toc:
        return []
    chapter_level = choose_toc_chapter_level(toc)
    entries = []
    for level, title, page in toc:
        normalized = normalize_title(title)
        if not normalized:
            continue
        if chapter_level:
            if level != chapter_level or not is_main_chapter_title(normalized):
                continue
        elif level > 2 and not is_chapter_title(normalized):
            continue
        page_number = max(1, int(page))
        if page_number > max_pages:
            continue
        entries.append({"level": level, "title": normalized, "page": page_number})
    if not entries:
        return []

    chapters = []
    for index, entry in enumerate(entries):
        start = entry["page"]
        next_page = entries[index + 1]["page"] if index + 1 < len(entries) else len(page_texts) + 1
        end = min(len(page_texts), max(start, next_page - 1))
        content = "\n".join(page_texts[start - 1 : end]).strip()
        if not content:
            continue
        chapters.append(make_chapter(len(chapters) + 1, entry["title"], start, end, content))
    return chapters


def choose_toc_chapter_level(toc: list[list[Any]]) -> int | None:
    counts: dict[int, int] = {}
    for level, title, _page in toc:
        normalized = normalize_title(title)
        if is_main_chapter_title(normalized):
            counts[level] = counts.get(level, 0) + 1
    if not counts:
        return None
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))[0][0]


def chapters_from_visual_titles(doc: Any, page_texts: list[str]) -> list[dict[str, Any]]:
    candidates = []
    page_limit = len(page_texts)
    for page_index in range(page_limit):
        page = doc.load_page(page_index)
        title = detect_visual_title(page)
        if title:
            candidates.append({"title": title, "page": page_index + 1})
    candidates = dedupe_title_candidates(candidates)
    if not candidates:
        return []
    intro = find_intro_before_first_chapter(page_texts, candidates[0]["page"])
    if intro:
        candidates.insert(0, intro)

    chapters = []
    for index, item in enumerate(candidates):
        start = item["page"]
        next_page = candidates[index + 1]["page"] if index + 1 < len(candidates) else page_limit + 1
        end = min(page_limit, max(start, next_page - 1))
        content = "\n".join(page_texts[start - 1 : end]).strip()
        if not content:
            continue
        chapters.append(make_chapter(len(chapters) + 1, item["title"], start, end, content))
    return chapters


def find_intro_before_first_chapter(page_texts: list[str], first_chapter_page: int) -> dict[str, Any] | None:
    start_index = max(0, first_chapter_page - 25)
    end_index = max(0, first_chapter_page - 1)
    for page_index in range(start_index, end_index):
        lines = [normalize_title(line) for line in page_texts[page_index].splitlines()[:20]]
        if any(line == "绪论" for line in lines) and not any(line == "目录" for line in lines):
            return {"title": "绪论", "page": page_index + 1}
    for page_index in range(start_index, end_index):
        text = page_texts[page_index]
        if "目录" in text:
            continue
        if "本章数字资源" in text or "局部解剖学regional anatomy" in text:
            return {"title": "绪论", "page": page_index + 1}
    return None


def detect_visual_title(page: Any) -> str | None:
    data = page.get_text("dict")
    spans = []
    for block in data.get("blocks", []):
        for line in block.get("lines", []):
            line_text = "".join(span.get("text", "") for span in line.get("spans", [])).strip()
            normalized = normalize_title(line_text)
            if not normalized or len(normalized) > 80:
                continue
            sizes = [float(span.get("size", 0)) for span in line.get("spans", []) if span.get("text", "").strip()]
            if not sizes:
                continue
            bbox = line.get("bbox", [0, 0, 0, 0])
            y0 = float(bbox[1])
            spans.append({"text": normalized, "size": max(sizes), "y0": y0})
    if not spans:
        return None
    body_sizes = sorted(item["size"] for item in spans)
    median_size = body_sizes[len(body_sizes) // 2]
    for item in spans[:12]:
        prominent = item["size"] >= median_size + 1.5 or item["size"] >= 15
        near_top = item["y0"] < page.rect.height * 0.38
        if near_top and prominent and is_main_chapter_title(item["text"]):
            return item["text"][:80]
    for item in spans[:8]:
        if is_main_chapter_title(item["text"]):
            return item["text"][:80]
    return None


def dedupe_title_candidates(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    deduped = []
    for item in candidates:
        if deduped and item["title"] == deduped[-1]["title"]:
            continue
        if deduped and item["page"] <= deduped[-1]["page"] + 2:
            previous_key = chapter_number_key(deduped[-1]["title"])
            current_key = chapter_number_key(item["title"])
            if previous_key and previous_key == current_key and len(item["title"]) > len(deduped[-1]["title"]):
                deduped[-1] = item
                continue
        deduped.append(item)
    return deduped


def fallback_chapters_from_pages(page_texts: list[str]) -> list[dict[str, Any]]:
    text = "\n".join(page_texts)
    chapters = split_text_into_chapters("PDF", text)
    if len(chapters) > 1:
        return chapters
    chunks = []
    buffer = []
    start_page = 1
    current_chars = 0
    for page_index, text in enumerate(page_texts, start=1):
        if not buffer:
            start_page = page_index
        buffer.append(text)
        current_chars += len(text)
        if current_chars >= 10000:
            content = "\n".join(buffer).strip()
            chunks.append(make_chapter(len(chunks) + 1, f"第 {len(chunks) + 1} 部分", start_page, page_index, content))
            buffer = []
            current_chars = 0
    if buffer:
        content = "\n".join(buffer).strip()
        chunks.append(make_chapter(len(chunks) + 1, f"第 {len(chunks) + 1} 部分", start_page, len(page_texts), content))
    return chunks


def make_chapter(index: int, title: str, page_start: int, page_end: int, content: str) -> dict[str, Any]:
    return {
        "chapter_id": f"ch_{index:03d}",
        "title": title,
        "page_start": page_start,
        "page_end": page_end,
        "content": content,
        "char_count": len(content),
    }


def normalize_title(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"^[\.\-·•\s]+|[\.\-·•\s]+$", "", text)
    return text


def is_chapter_title(text: str) -> bool:
    if not text or len(text) > 80:
        return False
    patterns = [
        r"^第[一二三四五六七八九十百千万\d]+[篇章节部编卷].*",
        r"^[一二三四五六七八九十]+[、.．]\s*[\u4e00-\u9fff].*",
        r"^\d{1,2}[.．、]\s*[\u4e00-\u9fffA-Za-z].*",
        r"^Chapter\s+\d+.*",
        r"^(绪论|总论|前言|概论|附录|参考文献|索引)$",
    ]
    return any(re.match(pattern, text, re.I) for pattern in patterns)


def is_main_chapter_title(text: str) -> bool:
    if not text or len(text) > 80:
        return False
    patterns = [
        r"^第[一二三四五六七八九十百千万\d]+章\s*[\u4e00-\u9fffA-Za-z].*",
        r"^第[一二三四五六七八九十百千万\d]+篇\s*[\u4e00-\u9fffA-Za-z].*",
        r"^第[一二三四五六七八九十百千万\d]+部\s*[\u4e00-\u9fffA-Za-z].*",
        r"^Chapter\s+\d+.*",
        r"^(绪论|总论|概论)$",
    ]
    return any(re.match(pattern, text, re.I) for pattern in patterns)


def chapter_number_key(text: str) -> str | None:
    match = re.match(r"^(第[一二三四五六七八九十百千万\d]+[章篇部])", text)
    if match:
        return match.group(1)
    match = re.match(r"^(Chapter\s+\d+)", text, re.I)
    if match:
        return match.group(1).lower()
    return text if text in {"绪论", "总论", "概论"} else None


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
