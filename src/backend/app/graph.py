from __future__ import annotations

from typing import Any

from .config import settings
from .llm import llm
from .store import store


GRAPH_SYSTEM = """你是医学教材知识图谱抽取专家。只输出 JSON，不要输出解释。
JSON 格式：
{
  "nodes": [
    {"name": "知识点", "definition": "定义", "category": "核心概念|机制|疾病|方法|现象", "evidence": "原文短引"}
  ],
  "edges": [
    {"source": "知识点A", "target": "知识点B", "relation_type": "prerequisite|parallel|contains|applies_to", "description": "关系说明"}
  ]
}
"""


async def build_graph(textbook_id: str, chapter_limit: int | None = None) -> dict[str, Any]:
    book = store.data["textbooks"].get(textbook_id)
    if not book:
        raise KeyError("Textbook not found")
    if not book.get("chapters"):
        raise ValueError("Textbook must be parsed before graph building")

    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    name_to_id: dict[str, str] = {}
    chapters = book["chapters"][: chapter_limit or settings.max_graph_chapters]
    for chapter in chapters:
        content = chapter["content"][:4500]
        data = await llm.chat_json(
            GRAPH_SYSTEM,
            f"教材：{book['title']}\n章节：{chapter['title']}\n页码：{chapter['page_start']}-{chapter['page_end']}\n正文：\n{content}",
        )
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
                        "category": raw.get("category", "核心概念"),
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
    graph = {"textbook_id": textbook_id, "nodes": nodes, "edges": edges}
    store.data["graphs"][textbook_id] = graph
    store.save()
    return graph
