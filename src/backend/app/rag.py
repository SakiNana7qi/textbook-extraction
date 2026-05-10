from __future__ import annotations

import math
from typing import Any

from .llm import llm
from .store import store


def chunk_text(text: str, size: int = 700, overlap: int = 100) -> list[str]:
    chunks = []
    step = max(1, size - overlap)
    for start in range(0, len(text), step):
        chunk = text[start : start + size].strip()
        if chunk:
            chunks.append(chunk)
    return chunks


async def build_index() -> dict[str, Any]:
    chunks: list[dict[str, Any]] = []
    for book in store.data["textbooks"].values():
        if book.get("status") != "done":
            continue
        for chapter in book.get("chapters", []):
            for index, text in enumerate(chunk_text(chapter.get("content", ""))):
                chunks.append(
                    {
                        "chunk_id": f"{book['textbook_id']}_{chapter['chapter_id']}_{index:03d}",
                        "textbook_id": book["textbook_id"],
                        "textbook_title": book["title"],
                        "chapter_title": chapter["title"],
                        "page": chapter["page_start"],
                        "text": text,
                    }
                )
    vectors: list[list[float]] = []
    for start in range(0, len(chunks), 64):
        vectors.extend(await llm.embed([item["text"] for item in chunks[start : start + 64]]))
    store.data["rag"] = {"chunks": chunks, "vectors": vectors, "status": "ready"}
    store.save()
    return {"status": "ready", "chunk_count": len(chunks)}


async def query(question: str, top_k: int = 5) -> dict[str, Any]:
    rag = store.data["rag"]
    if rag.get("status") != "ready":
        raise ValueError("RAG index is not ready")
    query_vec = (await llm.embed([question]))[0]
    scored = []
    for chunk, vec in zip(rag["chunks"], rag["vectors"]):
        scored.append((cosine(query_vec, vec), chunk))
    citations = [
        {
            **chunk,
            "score": round(score, 4),
        }
        for score, chunk in sorted(scored, key=lambda item: item[0], reverse=True)[:top_k]
    ]
    context = "\n\n".join(
        f"[{i + 1}] {item['textbook_title']} / {item['chapter_title']} / page {item['page']}\n{item['text']}"
        for i, item in enumerate(citations)
    )
    answer = await llm.chat(
        (
            "You are a rigorous medical textbook RAG assistant. Answer only from the provided context. "
            "Cite source numbers like [1]. If the context does not contain the answer, reply in Chinese: "
            "当前知识库中未找到相关信息。"
        ),
        f"Question: {question}\n\nContext:\n{context}",
        thinking=False,
        max_tokens=1200,
    )
    return {"question": question, "answer": answer, "citations": citations}


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)
