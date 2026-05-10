from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parents[3]
load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
TEXTBOOK_DIR = DATA_DIR / "textbooks"
UPLOAD_DIR = DATA_DIR / "uploads"
RUNTIME_DIR = BASE_DIR / "runtime"


class Settings:
    api_key = os.getenv("OPENAI_COMPATIBLE_API_KEY", "")
    base_url = os.getenv("OPENAI_COMPATIBLE_BASE_URL", "").rstrip("/")
    llm_model = os.getenv("LLM_MODEL", "deepseek-chat")
    embedding_model = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")
    max_parse_pages = int(os.getenv("MAX_PARSE_PAGES", "80"))
    max_graph_chapters = int(os.getenv("MAX_GRAPH_CHAPTERS", "12"))
    merge_similarity_threshold = float(os.getenv("MERGE_SIMILARITY_THRESHOLD", "0.82"))

    @property
    def chat_url(self) -> str:
        if not self.base_url:
            return ""
        return f"{self.base_url}/chat/completions"

    @property
    def embeddings_url(self) -> str:
        if not self.base_url:
            return ""
        return f"{self.base_url}/embeddings"

    def require_ai(self) -> None:
        missing = []
        if not self.api_key:
            missing.append("OPENAI_COMPATIBLE_API_KEY")
        if not self.base_url:
            missing.append("OPENAI_COMPATIBLE_BASE_URL")
        if missing:
            raise RuntimeError("Missing AI configuration: " + ", ".join(missing))


settings = Settings()


for directory in (TEXTBOOK_DIR, UPLOAD_DIR, RUNTIME_DIR):
    directory.mkdir(parents=True, exist_ok=True)
