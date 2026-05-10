const jsonHeaders = { "Content-Type": "application/json" };

async function request(path, options = {}) {
  const response = await fetch(path, options);
  if (!response.ok) {
    let detail = response.statusText;
    try {
      detail = (await response.json()).detail || detail;
    } catch {
      // ignore non-json errors
    }
    throw new Error(detail);
  }
  return response.json();
}

export const api = {
  textbooks: () => request("/api/textbooks"),
  upload: (files) => {
    const form = new FormData();
    Array.from(files).forEach((file) => form.append("files", file));
    return request("/api/textbooks/upload", { method: "POST", body: form });
  },
  parse: (id, maxPages) => {
    const suffix = maxPages ? `?max_pages=${maxPages}` : "";
    return request(`/api/textbooks/${id}/parse${suffix}`, { method: "POST" });
  },
  chapters: (id) => request(`/api/textbooks/${id}/chapters`),
  buildGraph: (id, chapterLimit = 8) => request(`/api/graphs/${id}/build?chapter_limit=${chapterLimit}`, { method: "POST" }),
  graphStatus: (id) => request(`/api/graphs/${id}/status`),
  graph: (id) => request(`/api/graphs/${id}`),
  graphs: () => request("/api/graphs"),
  usage: () => request("/api/usage"),
  aiConfig: () => request("/api/config/ai"),
  integrate: () => request("/api/integration/run", { method: "POST" }),
  decisions: () => request("/api/integration/decisions"),
  patchDecision: (id, payload) => request(`/api/integration/decisions/${id}`, {
    method: "PATCH",
    headers: jsonHeaders,
    body: JSON.stringify(payload),
  }),
  indexRag: () => request("/api/rag/index", { method: "POST" }),
  ragStatus: () => request("/api/rag/status"),
  query: (question) => request("/api/rag/query", {
    method: "POST",
    headers: jsonHeaders,
    body: JSON.stringify({ question, top_k: 5 }),
  }),
  chat: (message) => request("/api/chat", {
    method: "POST",
    headers: jsonHeaders,
    body: JSON.stringify({ message }),
  }),
  chatHistory: () => request("/api/chat/history"),
  report: () => request("/api/report"),
  generateReport: () => request("/api/report/generate", { method: "POST" }),
};
