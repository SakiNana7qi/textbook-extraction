from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi import BackgroundTasks, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .config import UPLOAD_DIR, mask_secret, settings
from .graph import build_graph_task, get_graph_job, set_graph_job
from .integration import run_integration, teacher_chat
from .parser import file_id, parse_textbook, register_existing_textbooks
from .rag import build_index, query
from .report import REPORT_PATH, generate_report
from .store import store


app = FastAPI(title="Textbook Knowledge Integration Agent")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class RagQuery(BaseModel):
    question: str
    top_k: int = 5


class ChatRequest(BaseModel):
    message: str


class DecisionPatch(BaseModel):
    action: str | None = None
    reason: str | None = None
    status: str | None = None


@app.on_event("startup")
def startup() -> None:
    register_existing_textbooks()


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/config/ai")
def ai_config() -> dict[str, Any]:
    return {
        "llm_base_url": settings.llm_base_url,
        "llm_model": settings.llm_model,
        "fast_llm_model": settings.fast_llm_model,
        "llm_api_key": mask_secret(settings.llm_api_key),
        "embedding_base_url": settings.embedding_base_url,
        "embedding_model": settings.embedding_model,
        "embedding_api_key": mask_secret(settings.embedding_api_key),
        "max_parse_pages": settings.max_parse_pages,
        "max_graph_chapters": settings.max_graph_chapters,
        "usage": store.data.get("usage", {"calls": [], "summary": {}}),
    }


@app.get("/api/usage")
def usage() -> dict[str, Any]:
    return store.data.get("usage", {"calls": [], "summary": {}})


@app.get("/api/textbooks")
def textbooks() -> list[dict[str, Any]]:
    return register_existing_textbooks()


@app.post("/api/textbooks/upload")
async def upload(files: list[UploadFile] = File(...)) -> list[dict[str, Any]]:
    saved = []
    for upload_file in files:
        target = UPLOAD_DIR / upload_file.filename
        content = await upload_file.read()
        target.write_bytes(content)
        tid = file_id(target)
        store.data["textbooks"][tid] = {
            "textbook_id": tid,
            "filename": target.name,
            "path": str(target),
            "format": target.suffix.lower().lstrip("."),
            "size": target.stat().st_size,
            "status": "pending",
            "title": target.stem,
            "total_pages": 0,
            "total_chars": 0,
            "chapters": [],
            "error": "",
        }
        saved.append(store.data["textbooks"][tid])
    store.save()
    return saved


@app.post("/api/textbooks/{textbook_id}/parse")
def parse(textbook_id: str, max_pages: int | None = None) -> dict[str, Any]:
    try:
        return parse_textbook(textbook_id, max_pages)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/textbooks/{textbook_id}/chapters")
def chapters(textbook_id: str) -> list[dict[str, Any]]:
    book = store.data["textbooks"].get(textbook_id)
    if not book:
        raise HTTPException(status_code=404, detail="Textbook not found")
    return book.get("chapters", [])


@app.post("/api/graphs/{textbook_id}/build")
async def graph_build(textbook_id: str, background_tasks: BackgroundTasks, chapter_limit: int | None = None) -> dict[str, Any]:
    try:
        book = store.data["textbooks"].get(textbook_id)
        if not book:
            raise ValueError("Textbook not found")
        if not book.get("chapters"):
            raise ValueError("Textbook must be parsed before graph building")

        current = get_graph_job(textbook_id)
        if current.get("status") == "running" and not is_stale_graph_job(current):
            return current

        total = chapter_limit or settings.max_graph_chapters
        job = set_graph_job(
            textbook_id,
            status="queued",
            current=0,
            total=total,
            message="图谱构建任务已进入后台队列",
            error="",
            warnings=[],
        )
        background_tasks.add_task(build_graph_task, textbook_id, chapter_limit)
        return job
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/graphs/{textbook_id}/status")
def graph_status(textbook_id: str) -> dict[str, Any]:
    return get_graph_job(textbook_id)


def is_stale_graph_job(job: dict[str, Any]) -> bool:
    updated_at = job.get("updated_at")
    if not updated_at:
        return True
    try:
        updated = datetime.fromisoformat(updated_at)
    except ValueError:
        return True
    return datetime.now() - updated > timedelta(minutes=5)


@app.get("/api/graphs/{textbook_id}")
def graph_get(textbook_id: str) -> dict[str, Any]:
    graph = store.data["graphs"].get(textbook_id)
    if not graph:
        raise HTTPException(status_code=404, detail="Graph not found")
    return graph


@app.get("/api/graphs")
def graphs() -> dict[str, Any]:
    return store.data["graphs"]


@app.post("/api/integration/run")
async def integration_run() -> dict[str, Any]:
    try:
        return await run_integration()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/integration/decisions")
def integration_decisions() -> dict[str, Any]:
    return store.data["integration"]


@app.patch("/api/integration/decisions/{decision_id}")
def patch_decision(decision_id: str, patch: DecisionPatch) -> dict[str, Any]:
    for decision in store.data["integration"].get("decisions", []):
        if decision["decision_id"] == decision_id:
            if patch.action:
                decision["action"] = patch.action
            if patch.reason:
                decision["reason"] = patch.reason
            if patch.status:
                decision["status"] = patch.status
            store.save()
            return decision
    raise HTTPException(status_code=404, detail="Decision not found")


@app.post("/api/rag/index")
async def rag_index() -> dict[str, Any]:
    try:
        return await build_index()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/rag/status")
def rag_status() -> dict[str, Any]:
    rag = store.data["rag"]
    return {"status": rag.get("status", "empty"), "chunk_count": len(rag.get("chunks", []))}


@app.post("/api/rag/query")
async def rag_query(payload: RagQuery) -> dict[str, Any]:
    try:
        return await query(payload.question, payload.top_k)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/chat")
async def chat(payload: ChatRequest) -> dict[str, Any]:
    try:
        return await teacher_chat(payload.message)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/chat/history")
def chat_history() -> list[dict[str, Any]]:
    return store.data["chat"]


@app.post("/api/report/generate")
def report_generate() -> dict[str, Any]:
    return generate_report()


@app.get("/api/report")
def report_get() -> dict[str, Any]:
    if not REPORT_PATH.exists():
        return generate_report()
    return {"path": str(REPORT_PATH), "markdown": REPORT_PATH.read_text(encoding="utf-8")}


@app.get("/api/report/download")
def report_download() -> FileResponse:
    if not REPORT_PATH.exists():
        generate_report()
    return FileResponse(Path(REPORT_PATH), filename="整合报告.md")
