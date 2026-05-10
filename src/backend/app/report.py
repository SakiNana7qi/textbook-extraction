from __future__ import annotations

from pathlib import Path
from typing import Any

from .config import BASE_DIR, settings
from .store import store


REPORT_PATH = BASE_DIR / "report" / "整合报告.md"


def generate_report() -> dict[str, Any]:
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    books = list(store.data["textbooks"].values())
    graphs = store.data["graphs"]
    integration = store.data["integration"]
    usage = store.data.get("usage", {"summary": {}, "calls": []})
    summary = integration.get("summary", {})
    decisions = integration.get("decisions", [])

    lines = [
        "# 教材知识整合报告",
        "",
        "## 整体概览",
        f"- 教材数量：{len(books)}",
        f"- 已解析教材：{sum(1 for b in books if b.get('status') == 'done')}",
        f"- 知识图谱数量：{len(graphs)}",
        f"- 知识点总数：{summary.get('node_count', sum(len(g.get('nodes', [])) for g in graphs.values()))}",
        f"- 整合决策数：{summary.get('decision_count', len(decisions))}",
        f"- 合并决策数：{summary.get('merge_count', 0)}",
        f"- 保留决策数：{summary.get('keep_count', 0)}",
        f"- 移除决策数：{summary.get('remove_count', 0)}",
        f"- 压缩比：{summary.get('compression_ratio', 0):.2%}",
        "",
        "## 模型与配置",
        f"- LLM：{settings.llm_model}",
        f"- 快速 LLM：{settings.fast_llm_model}",
        f"- Embedding：{settings.embedding_model}",
        f"- 最大解析页数：{settings.max_parse_pages}",
        f"- 图谱构建章节上限：{settings.max_graph_chapters}",
        f"- LLM 调用次数：{usage.get('summary', {}).get('total_calls', 0)}",
        f"- Prompt tokens：{usage.get('summary', {}).get('prompt_tokens', 0)}",
        f"- Completion tokens：{usage.get('summary', {}).get('completion_tokens', 0)}",
        "",
        "## 教材解析与章节结构",
    ]

    for book in books:
        lines.append(
            f"- {book.get('title', book.get('filename', '未知教材'))}："
            f"{len(book.get('chapters', []))} 个章节，{book.get('total_pages', 0)} 页，"
            f"{book.get('total_chars', 0)} 字符，状态 {book.get('status', 'unknown')}"
        )

    lines.extend(["", "## 知识图谱统计"])
    for graph in graphs.values():
        book = store.data["textbooks"].get(graph["textbook_id"], {})
        lines.append(
            f"- {book.get('title', graph['textbook_id'])}："
            f"{len(graph.get('nodes', []))} 个节点，{len(graph.get('edges', []))} 条关系"
        )

    lines.extend(["", "## 整合决策摘要"])
    if decisions:
        for decision in decisions[:40]:
            lines.append(
                f"- `{decision['decision_id']}` {decision['action']}：{decision['title']}；"
                f"置信度 {decision.get('confidence', 0)}；{decision['reason']}"
            )
    else:
        lines.append("- 尚未运行跨教材整合。")

    lines.extend(
        [
            "",
            "## 教学完整性说明",
            "系统以知识点为最小粒度保留来源教材、章节和页码引用。合并只处理语义等价或高度重复的表述；对互补、细化或单本教材独有的知识点默认保留，便于教师复核。",
            "",
            "## RAG 与教师交互",
            f"- RAG 状态：{store.data.get('rag', {}).get('status', 'empty')}",
            f"- RAG chunks：{len(store.data.get('rag', {}).get('chunks', []))}",
            f"- 教师对话轮次：{len(store.data.get('chat', []))}",
        ]
    )

    markdown = "\n".join(lines)
    REPORT_PATH.write_text(markdown, encoding="utf-8")
    return {"path": str(REPORT_PATH), "markdown": markdown}
