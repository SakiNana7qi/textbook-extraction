from __future__ import annotations

from pathlib import Path
from typing import Any

from .config import BASE_DIR
from .store import store


REPORT_PATH = BASE_DIR / "report" / "整合报告.md"


def generate_report() -> dict[str, Any]:
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    books = list(store.data["textbooks"].values())
    graphs = store.data["graphs"]
    integration = store.data["integration"]
    summary = integration.get("summary", {})
    decisions = integration.get("decisions", [])
    lines = [
        "# 教材知识整合报告",
        "",
        "## 整合概览",
        f"- 教材数量：{len(books)}",
        f"- 已解析教材：{sum(1 for b in books if b.get('status') == 'done')}",
        f"- 知识图谱数量：{len(graphs)}",
        f"- 知识点总数：{summary.get('node_count', 0)}",
        f"- 整合决策数：{summary.get('decision_count', 0)}",
        f"- 合并决策数：{summary.get('merge_count', 0)}",
        f"- 压缩比：{summary.get('compression_ratio', 0):.2%}",
        "",
        "## 知识图谱统计",
    ]
    for graph in graphs.values():
        book = store.data["textbooks"].get(graph["textbook_id"], {})
        lines.append(f"- {book.get('title', graph['textbook_id'])}：{len(graph.get('nodes', []))} 个节点，{len(graph.get('edges', []))} 条关系")
    lines.extend(["", "## 整合决策摘要"])
    for decision in decisions[:30]:
        lines.append(
            f"- `{decision['decision_id']}` {decision['action']}：{decision['title']}；置信度 {decision.get('confidence', 0)}；{decision['reason']}"
        )
    lines.extend(
        [
            "",
            "## 重点整合案例",
            "系统优先合并跨教材中语义等价、定义相近且来源互补的知识点；对仅在单本教材出现的专有知识点保留为互补内容。",
            "",
            "## 教学完整性说明",
            "整合版本以知识点为最小粒度，保留来源、章节和页码引用。合并只删除重复表述，不删除互补知识点；教师可通过对话继续调整任意整合决策。",
        ]
    )
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    return {"path": str(REPORT_PATH), "markdown": "\n".join(lines)}
