import React, { useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  BookOpen,
  Bot,
  FileText,
  GitMerge,
  MessageSquare,
  Network,
  Play,
  RefreshCcw,
  Search,
  Upload,
} from "lucide-react";
import { api } from "./api";
import "./styles.css";

const palette = ["#2563eb", "#0f766e", "#dc2626", "#7c3aed", "#ca8a04", "#0891b2", "#db2777"];

function App() {
  const [books, setBooks] = useState([]);
  const [selectedBookId, setSelectedBookId] = useState("");
  const [chapters, setChapters] = useState([]);
  const [graph, setGraph] = useState({ nodes: [], edges: [] });
  const [selectedNode, setSelectedNode] = useState(null);
  const [decisions, setDecisions] = useState({ decisions: [], summary: {} });
  const [ragStatus, setRagStatus] = useState({ status: "empty", chunk_count: 0 });
  const [usage, setUsage] = useState({ summary: {} });
  const [answer, setAnswer] = useState(null);
  const [report, setReport] = useState("");
  const [log, setLog] = useState("等待操作");
  const [busy, setBusy] = useState(false);
  const [graphQuery, setGraphQuery] = useState("");
  const [graphView, setGraphView] = useState("network");

  async function refresh() {
    const [bookList, decisionData, rag, usageData] = await Promise.all([
      api.textbooks(),
      api.decisions(),
      api.ragStatus(),
      api.usage(),
    ]);
    setBooks(bookList);
    setDecisions(decisionData);
    setRagStatus(rag);
    setUsage(usageData);
    if (!selectedBookId && bookList[0]) setSelectedBookId(bookList[0].textbook_id);
  }

  useEffect(() => {
    refresh().catch((error) => setLog(error.message));
  }, []);

  useEffect(() => {
    if (!selectedBookId) return;
    api.chapters(selectedBookId).then(setChapters).catch(() => setChapters([]));
    api.graph(selectedBookId).then(setGraph).catch(() => setGraph({ nodes: [], edges: [] }));
  }, [selectedBookId]);

  async function run(label, action) {
    setBusy(true);
    setLog(`${label} 中...`);
    try {
      const result = await action();
      setLog(`${label} 完成`);
      await refresh();
      return result;
    } catch (error) {
      setLog(`${label} 失败：${error.message}`);
      throw error;
    } finally {
      setBusy(false);
    }
  }

  const selectedBook = books.find((book) => book.textbook_id === selectedBookId);

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <BookOpen size={22} />
          <div>
            <strong>教材知识整合智能体</strong>
            <span>多教材去重、图谱、RAG 与教师复核</span>
          </div>
        </div>
        <Uploader
          onUpload={(files) => run("上传教材", async () => {
            await api.upload(files);
          })}
        />
        <div className="toolbar">
          <button onClick={() => refresh()} disabled={busy} title="刷新"><RefreshCcw size={16} /></button>
          <button
            onClick={() => selectedBookId && run("解析教材", async () => {
              const book = await api.parse(selectedBookId);
              setChapters(book.chapters || []);
            })}
            disabled={!selectedBookId || busy}
          >
            <Play size={16} /> 解析
          </button>
          <button
            onClick={() => selectedBookId && run("构建图谱", async () => {
              const builtGraph = await buildGraphWithProgress(selectedBookId, setLog);
              setGraph(builtGraph);
            })}
            disabled={!selectedBookId || busy}
          >
            <Network size={16} /> 图谱
          </button>
        </div>
        <BookList books={books} selectedBookId={selectedBookId} onSelect={setSelectedBookId} />
        <ChapterList chapters={chapters} />
      </aside>

      <section className="workspace">
        <div className="workspace-head">
          <div>
            <h1>{selectedBook?.title || "选择教材"}</h1>
            <p>
              {selectedBook
                ? `${selectedBook.format?.toUpperCase()} | ${formatSize(selectedBook.size)} | ${selectedBook.status}`
                : "上传或选择一本教材开始"}
            </p>
          </div>
          <div className="segmented">
            <button className={graphView === "network" ? "active" : ""} onClick={() => setGraphView("network")}>网络</button>
            <button className={graphView === "tree" ? "active" : ""} onClick={() => setGraphView("tree")}>树状</button>
            <button className={graphView === "matrix" ? "active" : ""} onClick={() => setGraphView("matrix")}>矩阵</button>
          </div>
        </div>
        <div className="graph-tools">
          <Search size={16} />
          <input value={graphQuery} onChange={(event) => setGraphQuery(event.target.value)} placeholder="搜索知识点" />
        </div>
        {graphView === "matrix" ? (
          <MatrixGraph graph={graph} query={graphQuery} />
        ) : (
          <GraphCanvas graph={graph} query={graphQuery} mode={graphView} onSelect={setSelectedNode} />
        )}
        <NodeDrawer node={selectedNode} onClose={() => setSelectedNode(null)} />
      </section>

      <aside className="panel">
        <StatusLine log={log} busy={busy} ragStatus={ragStatus} usage={usage} />
        <IntegrationPanel
          decisions={decisions}
          onRun={() => run("跨教材整合", async () => {
            setDecisions(await api.integrate());
          })}
        />
        <RagPanel
          answer={answer}
          onIndex={() => run("建立 RAG 索引", async () => setRagStatus(await api.indexRag()))}
          onAsk={(question) => run("RAG 问答", async () => setAnswer(await api.query(question)))}
        />
        <ChatPanel
          onSend={(message) => run("教师对话", async () => {
            await api.chat(message);
            setDecisions(await api.decisions());
          })}
        />
        <ReportPanel
          report={report}
          onGenerate={() => run("生成报告", async () => {
            const data = await api.generateReport();
            setReport(data.markdown);
          })}
          onLoad={() => api.report().then((data) => setReport(data.markdown)).catch((error) => setLog(error.message))}
        />
      </aside>
    </main>
  );
}

function Uploader({ onUpload }) {
  const [dragging, setDragging] = useState(false);
  return (
    <label
      className={`upload-zone ${dragging ? "dragging" : ""}`}
      onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
      onDragLeave={() => setDragging(false)}
      onDrop={(event) => {
        event.preventDefault();
        setDragging(false);
        if (event.dataTransfer.files.length) onUpload(event.dataTransfer.files);
      }}
    >
      <Upload size={20} />
      <span>拖拽或点击上传 PDF / MD / TXT / DOCX</span>
      <input type="file" multiple onChange={(event) => event.target.files?.length && onUpload(event.target.files)} />
    </label>
  );
}

async function buildGraphWithProgress(textbookId, setLog) {
  await api.buildGraph(textbookId);
  for (let attempt = 0; attempt < 720; attempt += 1) {
    await sleep(2000);
    const status = await api.graphStatus(textbookId);
    const total = status.total || 0;
    const current = status.current || 0;
    const message = status.message || status.status;
    setLog(`构建图谱 ${current}/${total}：${message}`);
    if (status.status === "done") return api.graph(textbookId);
    if (status.status === "failed") throw new Error(status.error || status.message || "图谱构建失败");
  }
  throw new Error("图谱构建仍在运行，请稍后刷新状态");
}

function sleep(ms) {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

function BookList({ books, selectedBookId, onSelect }) {
  return (
    <div className="list-section">
      <h2>教材</h2>
      <div className="book-list">
        {books.map((book, index) => (
          <button
            key={book.textbook_id}
            className={`book-row ${book.textbook_id === selectedBookId ? "selected" : ""}`}
            onClick={() => onSelect(book.textbook_id)}
          >
            <span className="source-dot" style={{ background: palette[index % palette.length] }} />
            <span>
              <strong>{book.title}</strong>
              <small>{book.status} | {formatSize(book.size)}</small>
            </span>
          </button>
        ))}
      </div>
    </div>
  );
}

function ChapterList({ chapters }) {
  return (
    <div className="list-section chapters">
      <h2>章节结构</h2>
      {chapters.slice(0, 40).map((chapter) => (
        <div className="chapter-row" key={chapter.chapter_id}>
          <strong>{chapter.title}</strong>
          <small>第 {chapter.page_start}-{chapter.page_end} 页 | {chapter.char_count} 字</small>
        </div>
      ))}
      {!chapters.length && <p className="empty">解析后显示章节。</p>}
    </div>
  );
}

function GraphCanvas({ graph, query, mode, onSelect }) {
  const layout = useMemo(() => layoutGraph(graph, mode), [graph, mode]);
  const lower = query.trim().toLowerCase();
  return (
    <svg className="graph-canvas" viewBox="0 0 1100 720" role="img">
      <rect width="1100" height="720" fill="transparent" />
      {layout.edges.map((edge, index) => {
        const source = layout.nodeMap.get(edge.source);
        const target = layout.nodeMap.get(edge.target);
        if (!source || !target) return null;
        return (
          <g key={`${edge.source}-${edge.target}-${index}`}>
            <line x1={source.x} y1={source.y} x2={target.x} y2={target.y} className={`edge edge-${edge.relation_type}`} />
            <text x={(source.x + target.x) / 2} y={(source.y + target.y) / 2} className="edge-label">{edge.relation_type}</text>
          </g>
        );
      })}
      {layout.nodes.map((node) => {
        const matched = lower && node.name.toLowerCase().includes(lower);
        return (
          <g key={node.id} transform={`translate(${node.x} ${node.y})`} className={matched ? "matched" : ""} onClick={() => onSelect(node)}>
            <circle r={18 + Math.min(22, (node.frequency || 1) * 4)} fill={node.color} />
            <text y={5}>{node.name.slice(0, 12)}</text>
          </g>
        );
      })}
      {!layout.nodes.length && <text x="550" y="360" className="empty-graph">构建图谱后显示知识点网络</text>}
    </svg>
  );
}

function MatrixGraph({ graph, query }) {
  const nodes = (graph.nodes || []).slice(0, 24);
  const ids = new Set(nodes.map((node) => node.id));
  const edgeSet = new Set((graph.edges || []).filter((edge) => ids.has(edge.source) && ids.has(edge.target)).map((edge) => `${edge.source}-${edge.target}`));
  const cell = 26;
  const lower = query.trim().toLowerCase();
  return (
    <div className="matrix-wrap">
      <svg width="100%" viewBox={`0 0 900 ${120 + nodes.length * cell}`}>
        {nodes.map((node, i) => (
          <g key={`row-${node.id}`}>
            <text x="220" y={110 + i * cell} textAnchor="end" className={lower && node.name.toLowerCase().includes(lower) ? "matrix-hit" : ""}>{node.name.slice(0, 16)}</text>
            <text x={240 + i * cell} y="82" transform={`rotate(-60 ${240 + i * cell} 82)`}>{node.name.slice(0, 10)}</text>
          </g>
        ))}
        {nodes.map((source, row) => nodes.map((target, col) => (
          <rect
            key={`${source.id}-${target.id}`}
            x={230 + col * cell}
            y={92 + row * cell}
            width="20"
            height="20"
            rx="3"
            className={edgeSet.has(`${source.id}-${target.id}`) ? "matrix-cell active" : "matrix-cell"}
          />
        )))}
      </svg>
    </div>
  );
}

function NodeDrawer({ node, onClose }) {
  if (!node) return null;
  return (
    <div className="node-drawer">
      <button className="close" onClick={onClose}>x</button>
      <h2>{node.name}</h2>
      <p>{node.definition}</p>
      <dl>
        <dt>类别</dt><dd>{node.category}</dd>
        <dt>章节</dt><dd>{node.chapter}</dd>
        <dt>页码</dt><dd>{node.page}</dd>
        <dt>来源</dt><dd>{node.source_textbook}</dd>
        <dt>证据</dt><dd>{node.evidence || "由章节上下文抽取"}</dd>
      </dl>
    </div>
  );
}

function IntegrationPanel({ decisions, onRun }) {
  const items = decisions.decisions || [];
  const summary = decisions.summary || {};
  return (
    <section className="panel-section">
      <header><GitMerge size={17} /><h2>跨教材整合</h2><button onClick={onRun}><Play size={15} /></button></header>
      <div className="metrics">
        <span>{summary.merge_count || 0}<small>合并</small></span>
        <span>{summary.decision_count || 0}<small>决策</small></span>
        <span>{summary.compression_ratio ? `${(summary.compression_ratio * 100).toFixed(1)}%` : "0%"}<small>压缩比</small></span>
      </div>
      <div className="decision-list">
        {items.slice(0, 8).map((item) => (
          <article key={item.decision_id}>
            <strong>{item.action} | {item.title}</strong>
            <p>{item.reason}</p>
          </article>
        ))}
      </div>
    </section>
  );
}

function RagPanel({ answer, onIndex, onAsk }) {
  const [question, setQuestion] = useState("");
  return (
    <section className="panel-section">
      <header><Bot size={17} /><h2>RAG 问答</h2><button onClick={onIndex}><Network size={15} /></button></header>
      <div className="inline-form">
        <input value={question} onChange={(event) => setQuestion(event.target.value)} placeholder="输入教材问题" />
        <button onClick={() => question.trim() && onAsk(question)}><Search size={15} /></button>
      </div>
      {answer && (
        <div className="answer">
          <p>{answer.answer}</p>
          {(answer.citations || []).map((item) => (
            <details key={item.chunk_id}>
              <summary>{item.textbook_title} | {item.chapter_title} | 第 {item.page} 页 | {item.score}</summary>
              <p>{item.text}</p>
            </details>
          ))}
        </div>
      )}
    </section>
  );
}

function ChatPanel({ onSend }) {
  const [message, setMessage] = useState("");
  return (
    <section className="panel-section">
      <header><MessageSquare size={17} /><h2>教师对话</h2></header>
      <div className="inline-form">
        <input value={message} onChange={(event) => setMessage(event.target.value)} placeholder="例如：保留病理学对炎症的定义" />
        <button onClick={() => message.trim() && onSend(message)}><Play size={15} /></button>
      </div>
    </section>
  );
}

function ReportPanel({ report, onGenerate, onLoad }) {
  return (
    <section className="panel-section report-panel">
      <header><FileText size={17} /><h2>报告</h2><button onClick={onGenerate}><Play size={15} /></button><button onClick={onLoad}><RefreshCcw size={15} /></button></header>
      <pre>{report || "生成后显示 report/整合报告.md 内容。"}</pre>
    </section>
  );
}

function StatusLine({ log, busy, ragStatus, usage }) {
  const summary = usage?.summary || {};
  return (
    <div className="status-line">
      <span className={busy ? "spinner" : "status-dot"} />
      <strong>{log}</strong>
      <small>RAG：{ragStatus.status} | {ragStatus.chunk_count} chunks</small>
      <small>LLM：{summary.total_calls || 0} calls | {summary.prompt_tokens || 0}/{summary.completion_tokens || 0} tokens</small>
    </div>
  );
}

function layoutGraph(graph, mode) {
  const nodes = (graph.nodes || []).map((node, index) => ({
    ...node,
    color: palette[Math.abs(hash(node.source_textbook_id || node.source_textbook || "")) % palette.length],
    x: 0,
    y: 0,
    index,
  }));
  const edges = graph.edges || [];
  const centerX = 550;
  const centerY = 360;
  const radius = 260;
  nodes.forEach((node, index) => {
    if (mode === "tree") {
      const level = index % 4;
      const row = Math.floor(index / 4);
      node.x = 180 + level * 240;
      node.y = 110 + row * 90;
    } else {
      const angle = (index / Math.max(nodes.length, 1)) * Math.PI * 2;
      node.x = centerX + Math.cos(angle) * (radius - (index % 3) * 48);
      node.y = centerY + Math.sin(angle) * (radius - (index % 4) * 32);
    }
  });
  return { nodes, edges, nodeMap: new Map(nodes.map((node) => [node.id, node])) };
}

function hash(text) {
  return Array.from(text).reduce((value, char) => value + char.charCodeAt(0), 0);
}

function formatSize(size = 0) {
  if (size > 1024 * 1024) return `${(size / 1024 / 1024).toFixed(1)} MB`;
  if (size > 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${size} B`;
}

createRoot(document.getElementById("root")).render(<App />);
