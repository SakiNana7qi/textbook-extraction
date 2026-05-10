from __future__ import annotations

from itertools import combinations
from typing import Any

from .config import settings
from .llm import llm
from .rag import cosine
from .store import store


INTEGRATION_SYSTEM = """You are a medical textbook integration expert.
Decide whether two knowledge nodes from different textbooks describe the same concept.
Return JSON only: {"equivalent": true, "reason": "short Chinese reason", "confidence": 0.0}
Be conservative: merge only when the medical concept and teaching level are the same.
"""


async def run_integration() -> dict[str, Any]:
    nodes = []
    for graph in store.data["graphs"].values():
        nodes.extend(graph.get("nodes", []))
    if len(nodes) < 2:
        raise ValueError("Build at least two knowledge graphs before integration")

    texts = [f"{node['name']}: {node.get('definition', '')}" for node in nodes]
    vectors: list[list[float]] = []
    for start in range(0, len(texts), 64):
        vectors.extend(await llm.embed(texts[start : start + 64]))

    decisions: list[dict[str, Any]] = []
    used: set[str] = set()
    for (i, left), (j, right) in combinations(enumerate(nodes), 2):
        if left["source_textbook_id"] == right["source_textbook_id"]:
            continue
        similarity = cosine(vectors[i], vectors[j])
        if similarity < settings.merge_similarity_threshold:
            continue
        verdict = await llm.chat_json(
            INTEGRATION_SYSTEM,
            (
                f"Node A: {left['name']} - {left.get('definition', '')}\n"
                f"Node B: {right['name']} - {right.get('definition', '')}\n"
                f"Embedding similarity: {similarity:.3f}"
            ),
            thinking=False,
            max_tokens=500,
            json_mode=True,
        )
        if verdict.get("equivalent"):
            did = f"merge_{len(decisions) + 1:04d}"
            decisions.append(
                {
                    "decision_id": did,
                    "action": "merge",
                    "affected_nodes": [left["id"], right["id"]],
                    "result_node": f"merged_node_{len(decisions) + 1:04d}",
                    "title": f"{left['name']} / {right['name']}",
                    "reason": verdict.get("reason", "语义等价，合并保留更完整定义。"),
                    "confidence": round(float(verdict.get("confidence", similarity)), 3),
                    "status": "accepted",
                }
            )
            used.update([left["id"], right["id"]])

    for node in nodes:
        if node["id"] not in used:
            decisions.append(
                {
                    "decision_id": f"keep_{len(decisions) + 1:04d}",
                    "action": "keep",
                    "affected_nodes": [node["id"]],
                    "result_node": node["id"],
                    "title": node["name"],
                    "reason": "未发现跨教材等价知识点，保留为互补内容。",
                    "confidence": 1.0,
                    "status": "accepted",
                }
            )

    original_chars = sum(book.get("total_chars", 0) for book in store.data["textbooks"].values())
    essence_chars = estimate_essence_chars(decisions, nodes)
    summary = {
        "node_count": len(nodes),
        "decision_count": len(decisions),
        "merge_count": sum(1 for item in decisions if item["action"] == "merge"),
        "keep_count": sum(1 for item in decisions if item["action"] == "keep"),
        "remove_count": sum(1 for item in decisions if item["action"] == "remove"),
        "original_chars": original_chars,
        "integrated_chars": essence_chars,
        "compression_ratio": round(essence_chars / original_chars, 4) if original_chars else 0,
    }
    store.data["integration"] = {"decisions": decisions, "summary": summary}
    store.save()
    return store.data["integration"]


def estimate_essence_chars(decisions: list[dict[str, Any]], nodes: list[dict[str, Any]]) -> int:
    node_map = {node["id"]: node for node in nodes}
    total = 0
    for decision in decisions:
        if decision["action"] == "remove":
            continue
        affected = [node_map[node_id] for node_id in decision.get("affected_nodes", []) if node_id in node_map]
        if affected:
            best = max(affected, key=lambda node: len(node.get("definition", "")))
            total += len(best.get("name", "")) + len(best.get("definition", "")) + len(decision.get("reason", ""))
        else:
            total += len(decision.get("title", "")) + len(decision.get("reason", ""))
    return total


async def teacher_chat(message: str) -> dict[str, Any]:
    decisions = store.data["integration"].get("decisions", [])
    context = "\n".join(
        f"{item['decision_id']} {item['action']} {item['title']} {item['reason']}"
        for item in decisions[:50]
    )
    result = await llm.chat_json(
        "You are a teacher-collaboration assistant. Modify one integration decision based on the teacher message. Return JSON only.",
        (
            f"Teacher message: {message}\n"
            f"Current decisions:\n{context}\n"
            'JSON: {"reply":"short Chinese reply","decision_id":"id or empty","action":"merge|keep|remove|unchanged","reason":"new reason"}'
        ),
        thinking=False,
        max_tokens=700,
        json_mode=True,
    )
    changed = None
    decision_id = result.get("decision_id")
    for decision in decisions:
        if decision["decision_id"] == decision_id:
            if result.get("action") in {"merge", "keep", "remove"}:
                decision["action"] = result["action"]
            if result.get("reason"):
                decision["reason"] = result["reason"]
            changed = decision
            break
    record = {"role": "teacher", "message": message, "assistant": result.get("reply", ""), "changed": changed}
    store.data["chat"].append(record)
    store.save()
    return record
