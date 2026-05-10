from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parents[3]
load_dotenv(BASE_DIR / ".env", override=True)

DATA_DIR = BASE_DIR / "data"
TEXTBOOK_DIR = DATA_DIR / "textbooks"
UPLOAD_DIR = DATA_DIR / "uploads"
RUNTIME_DIR = BASE_DIR / "runtime"


class Settings:
    llm_api_key = os.getenv("LLM_API_KEY") or os.getenv("OPENAI_COMPATIBLE_API_KEY", "")
    llm_base_url = (os.getenv("LLM_BASE_URL") or os.getenv("OPENAI_COMPATIBLE_BASE_URL", "")).rstrip("/")
    llm_model = os.getenv("LLM_MODEL", "deepseek-chat")
    fast_llm_model = os.getenv("FAST_LLM_MODEL") or llm_model
    embedding_api_key = os.getenv("EMBEDDING_API_KEY", "")
    embedding_base_url = os.getenv("EMBEDDING_BASE_URL", "").rstrip("/")
    embedding_model = os.getenv("EMBEDDING_MODEL", "Qwen/Qwen3-Embedding-8B")
    max_parse_pages = int(os.getenv("MAX_PARSE_PAGES", "80"))
    max_graph_chapters = int(os.getenv("MAX_GRAPH_CHAPTERS", "12"))
    merge_similarity_threshold = float(os.getenv("MERGE_SIMILARITY_THRESHOLD", "0.82"))

    @property
    def chat_url(self) -> str:
        if not self.llm_base_url:
            return ""
        return f"{self.llm_base_url}/chat/completions"

    @property
    def embeddings_url(self) -> str:
        if not self.embedding_base_url:
            return ""
        return f"{self.embedding_base_url}/embeddings"

    def require_llm(self) -> None:
        missing = []
        if not self.llm_api_key:
            missing.append("LLM_API_KEY")
        if not self.llm_base_url:
            missing.append("LLM_BASE_URL")
        if missing:
            raise RuntimeError("Missing LLM configuration: " + ", ".join(missing))

    def require_embedding(self) -> None:
        missing = []
        if not self.embedding_api_key:
            missing.append("EMBEDDING_API_KEY")
        if not self.embedding_base_url:
            missing.append("EMBEDDING_BASE_URL")
        if missing:
            raise RuntimeError("Missing embedding configuration: " + ", ".join(missing))


settings = Settings()


for directory in (TEXTBOOK_DIR, UPLOAD_DIR, RUNTIME_DIR):
    directory.mkdir(parents=True, exist_ok=True)


def mask_secret(value: str) -> str:
    if not value:
        return "missing"
    if len(value) <= 8:
        return "***"
    return f"{value[:3]}...{value[-4:]}"
