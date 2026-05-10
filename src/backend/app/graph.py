from __future__ import annotations

from datetime import datetime
from typing import Any

from .config import settings
from .llm import llm
from .store import store


GRAPH_SYSTEM = """You are a medical textbook knowledge-graph extraction expert.
Extract core teaching concepts and relationships from one textbook chapter.

Return JSON only. Do not return Markdown or explanations.
Required JSON shape:
{
  "nodes": [
    {
      "name": "concept name, in Chinese if the source is Chinese",
      "definition": "short definition grounded in the chapter",
      "category": "core_concept|mechanism|disease|method|phenomenon|structure|function",
      "evidence": "short source phrase from the chapter"
    }
  ],
  "edges": [
    {
      "source": "node name A",
      "target": "node name B",
      "relation_type": "prerequisite|parallel|contains|applies_to",
      "description": "relationship explanation"
    }
  ]
}

Constraints:
- Extract 6 to 12 important nodes per chapter.
- source and target must exactly match node names in nodes.
- Do not invent facts outside the chapter.
"""


def get_graph_job(textbook_id: str) -> dict[str, Any]:
    return store.data.setdefault("graph_jobs", {}).get(
        textbook_id,
        {
            "textbook_id": textbook_id,
            "status": "idle",
            "current": 0,
            "total": 0,
            "message": "idle",
            "error": "",
            "warnings": [],
        },
    )


def set_graph_job(textbook_id: str, **updates: Any) -> dict[str, Any]:
    jobs = store.data.setdefault("graph_jobs", {})
    job = jobs.setdefault(
        textbook_id,
        {
            "textbook_id": textbook_id,
            "status": "idle",
            "current": 0,
            "total": 0,
            "message": "idle",
            "error": "",
            "warnings": [],
        },
    )
    job.update(updates)
    job["updated_at"] = datetime.now().isoformat(timespec="seconds")
    store.save()
    return job


async def build_graph_task(textbook_id: str, chapter_limit: int | None = None) -> None:
    try:
        await build_graph(textbook_id, chapter_limit)
    except Exception as exc:
        set_graph_job(textbook_id, status="failed", error=str(exc), message=f"Graph build failed: {exc}")


async def build_graph(textbook_id: str, chapter_limit: int | None = None) -> dict[str, Any]:
    book = store.data["textbooks"].get(textbook_id)
    if not book:
        raise KeyError("Textbook not found")
    if not book.get("chapters"):
        raise ValueError("Textbook must be parsed before graph building")

    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    warnings: list[str] = []
    name_to_id: dict[str, str] = {}
    chapters = book["chapters"][: chapter_limit or settings.max_graph_chapters]
    set_graph_job(
        textbook_id,
        status="running",
        current=0,
        total=len(chapters),
        message=f"Using fast model {settings.fast_llm_model}",
        error="",
        warnings=[],
    )

    for index, chapter in enumerate(chapters, start=1):
        set_graph_job(
            textbook_id,
            current=index - 1,
            total=len(chapters),
            message=f"Processing chapter {index}/{len(chapters)}: {chapter['title']}",
        )
        content = chapter["content"][:4500]
        try:
            data = await llm.chat_json(
                GRAPH_SYSTEM,
                (
                    f"Textbook: {book['title']}\n"
                    f"Chapter: {chapter['title']}\n"
                    f"Pages: {chapter['page_start']}-{chapter['page_end']}\n"
                    f"Content:\n{content}"
                ),
                model=settings.fast_llm_model,
                thinking=False,
                max_tokens=1000000,
                json_mode=True,
            )
            add_graph_items(textbook_id, book, chapter, data, nodes, edges, name_to_id)
        except Exception as exc:
            warning = f"{chapter['title']} extraction failed: {exc}"
            warnings.append(warning)
            set_graph_job(textbook_id, warnings=warnings, message=warning)

    if not nodes:
        raise RuntimeError("No graph nodes were generated. Check LLM API, model output, and parsed chapter content.")

    graph = {"textbook_id": textbook_id, "nodes": nodes, "edges": edges}
    store.data["graphs"][textbook_id] = graph
    set_graph_job(
        textbook_id,
        status="done",
        current=len(chapters),
        total=len(chapters),
        message=f"Done with {len(nodes)} nodes and {len(edges)} edges",
        warnings=warnings,
    )
    store.save()
    return graph


def add_graph_items(
    textbook_id: str,
    book: dict[str, Any],
    chapter: dict[str, Any],
    data: dict[str, Any],
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    name_to_id: dict[str, str],
) -> None:
    for raw in data.get("nodes", []):
        name = str(raw.get("name", "")).strip()
        if not name:
            continue
        if name not in name_to_id:
            node_id = f"{textbook_id}_node_{len(nodes) + 1:04d}"
            name_to_id[name] = node_id
            nodes.append(
                {
                    "id": node_id,
                    "name": name,
                    "definition": raw.get("definition", ""),
                    "category": raw.get("category", "core_concept"),
                    "chapter": chapter["title"],
                    "page": chapter["page_start"],
                    "source_textbook": book["title"],
                    "source_textbook_id": textbook_id,
                    "evidence": raw.get("evidence", ""),
                    "frequency": 1,
                }
            )
        else:
            node = next(item for item in nodes if item["id"] == name_to_id[name])
            node["frequency"] += 1

    for raw in data.get("edges", []):
        source_name = str(raw.get("source", "")).strip()
        target_name = str(raw.get("target", "")).strip()
        if source_name in name_to_id and target_name in name_to_id:
            edges.append(
                {
                    "source": name_to_id[source_name],
                    "target": name_to_id[target_name],
                    "relation_type": raw.get("relation_type", "parallel"),
                    "description": raw.get("description", ""),
                }
            )

