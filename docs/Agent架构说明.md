# Agent 架构说明

## 架构总览

```mermaid
flowchart TD
  Teacher[学科教师] --> UI[Web 控制台]
  UI --> Orchestrator[任务编排 Agent]
  Orchestrator --> ParseAgent[解析 Agent]
  Orchestrator --> GraphAgent[图谱 Agent]
  Orchestrator --> MergeAgent[整合 Agent]
  Orchestrator --> RagAgent[RAG Agent]
  Orchestrator --> DialogueAgent[教师协同 Agent]
  Orchestrator --> ReportAgent[报告 Agent]
  GraphAgent --> LLM[LLM]
  MergeAgent --> LLM
  RagAgent --> LLM
  RagAgent --> Embed[Embedding]
  DialogueAgent --> Decisions[整合决策]
```

## 设计决策

系统采用单服务内的多 Agent 职责拆分，而不是多个独立进程。这样可以在黑客松时间内降低部署复杂度，同时保留清晰的职责边界。

- 解析 Agent：负责多格式文件读取、章节识别和页码元数据。
- 图谱 Agent：负责章节级知识点与关系抽取。
- 整合 Agent：负责跨教材候选召回、等价判定和压缩统计。
- RAG Agent：负责 chunk、embedding、检索和带引用回答。
- 教师协同 Agent：负责把教师自然语言意见转化为决策修改。
- 报告 Agent：负责汇总统计、案例和教学完整性说明。

## 数据流与调用链路

教师在 Web 控制台触发任务；任务编排 Agent 调用对应能力模块，并把中间结果写入 `runtime/state.json`。所有 LLM 调用都通过 OpenAI-compatible 接口，便于替换模型供应商。

## 取舍与权衡

- 使用真实 LLM 提升抽取与整合可信度，但依赖网络、Key 和额度。
- 本地 JSON 存储部署简单，但不适合多人并发；生产环境应迁移到数据库。
- SVG 图谱满足演示交互，复杂大图后续可升级到 G6、Cytoscape 或 WebGL。
- 默认限制解析页数和图谱章节数，避免大 PDF 在演示时长时间阻塞。

## 创新点

- 以知识图谱作为 RAG 和压缩整合之间的中间表示。
- embedding 候选召回和 LLM 裁决结合，降低误合并风险。
- 教师通过对话修改整合决策，让系统从一次性生成变成可迭代协同。
