# 教材知识整合智能体

面向 AI 全栈黑客松的医学多教材整合系统。系统读取 `data/textbooks` 中的 7 本教材 PDF，提供教材解析、知识图谱构建、跨教材去重整合、RAG 问答、教师对话调整和整合报告生成。

## 技术栈

- 后端：FastAPI、PyMuPDF、OpenAI-compatible Chat/Embedding API
- 前端：React、Vite、SVG 知识图谱
- 存储：本地 JSON 状态文件，运行时数据位于 `runtime/`

## 环境变量

必须配置真实模型服务；未配置或调用失败时接口会直接报错。复制 `.env.example` 为 `.env`，填入自己的模型配置。

```powershell
Copy-Item .env.example .env
```

LLM 和 embedding 可以使用不同服务。`LLM_BASE_URL` 需要兼容 `/chat/completions`，`EMBEDDING_BASE_URL` 需要兼容 `/embeddings`。旧的 `OPENAI_COMPATIBLE_API_KEY` / `OPENAI_COMPATIBLE_BASE_URL` 仍可作为 LLM 兼容兜底，但推荐使用 `.env.example` 中的拆分配置。

图谱抽取会优先使用 `FAST_LLM_MODEL`，适合配置为更快更便宜的模型，例如 `deepseek-v4-flash`；未设置时回退到 `LLM_MODEL`。

如果通过公网域名、内网穿透或部署平台访问 Vite 开发服务器，在 `.env` 中设置 `VITE_ALLOWED_HOSTS`，多个 host 用英文逗号分隔；临时演示也可设为 `*`。

## 本地启动

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
npm install --prefix src/frontend
npm run dev:api
```

另开一个终端：

```powershell
npm run dev:web
```

访问 `http://127.0.0.1:5173`。

## 使用流程

1. 左侧选择 `data/textbooks` 中的教材，或上传 PDF / Markdown / TXT / DOCX。
2. 点击“解析”，系统逐页解析教材并生成章节结构。
3. 点击“图谱”，系统调用 LLM 抽取知识点和关系。
4. 至少两本教材完成图谱后，在右侧运行“跨教材整合”。
5. 点击“建立 RAG 索引”，再输入问题获得带来源引用的回答。
6. 在“教师对话”中输入调整意见，修改整合决策。
7. 点击“报告”生成 `report/整合报告.md`。

## API 文档

启动后访问 `http://127.0.0.1:8010/docs` 查看 Swagger 文档。核心接口见 `docs/接口文档.md`。

## 提交说明

- PDF 教材不提交到 GitHub，`.gitignore` 已忽略 `data/textbooks/*.pdf`。
- 运行状态、上传文件和缓存不提交。
- 文档和报告位于 `docs/`、`report/`。
