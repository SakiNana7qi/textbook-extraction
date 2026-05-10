from __future__ import annotations

from itertools import combinations
from typing import Any

from .config import settings
from .llm import llm
from .rag import cosine
from .store import store


async def run_integration() -> dict[str, Any]:
    nodes = []
    for graph in store.data["graphs"].values():
        nodes.extend(graph.get("nodes", []))
    if len(nodes) < 2:
        raise ValueError("Build at least two knowledge graphs before integration")

    texts = [f"{node['name']}：{node.get('definition', '')}" for node in nodes]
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
            "你是教材知识点去重专家。判断两个知识点是否表达同一概念。只输出 JSON。",
            f"""输出格式：{{"equivalent": true, "reason": "理由", "confidence": 0.0}}
知识点A：{left['name']} - {left.get('definition', '')}
知识点B：{right['name']} - {right.get('definition', '')}
相似度：{similarity:.3f}""",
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
                    "reason": "未发现跨教材等价知识点，保留作为互补内容。",
                    "confidence": 1.0,
                    "status": "accepted",
                }
            )

    original_chars = sum(book.get("total_chars", 0) for book in store.data["textbooks"].values())
    kept_chars = sum(len(decision["reason"]) + len(decision["title"]) * 20 for decision in decisions)
    summary = {
        "node_count": len(nodes),
        "decision_count": len(decisions),
        "merge_count": sum(1 for item in decisions if item["action"] == "merge"),
        "original_chars": original_chars,
        "integrated_chars": kept_chars,
        "compression_ratio": round(kept_chars / original_chars, 4) if original_chars else 0,
    }
    store.data["integration"] = {"decisions": decisions, "summary": summary}
    store.save()
    return store.data["integration"]


async def teacher_chat(message: str) -> dict[str, Any]:
    decisions = store.data["integration"].get("decisions", [])
    context = "\n".join(
        f"{item['decision_id']} {item['action']} {item['title']} {item['reason']}"
        for item in decisions[:50]
    )
    result = await llm.chat_json(
        "你是教师协同整合助手。根据教师意见修改一条整合决策。只输出 JSON。",
        f"""教师输入：{message}
当前决策：
{context}
输出格式：{{"reply":"给教师的简短回复","decision_id":"要修改的ID或空","action":"merge|keep|remove|不变","reason":"新理由"}}""",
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
