from __future__ import annotations

import json
from pathlib import Path
from threading import Lock
from typing import Any

from .config import RUNTIME_DIR


class JsonStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or RUNTIME_DIR / "state.json"
        self.lock = Lock()
        self.data: dict[str, Any] = {
            "textbooks": {},
            "graphs": {},
            "graph_jobs": {},
            "integration": {"decisions": [], "summary": {}},
            "rag": {"chunks": [], "vectors": [], "status": "empty"},
            "chat": [],
        }
        self.load()

    def load(self) -> None:
        if self.path.exists():
            self.data.update(json.loads(self.path.read_text(encoding="utf-8")))
        self.data.setdefault("textbooks", {})
        self.data.setdefault("graphs", {})
        self.data.setdefault("graph_jobs", {})
        self.data.setdefault("integration", {"decisions": [], "summary": {}})
        self.data.setdefault("rag", {"chunks": [], "vectors": [], "status": "empty"})
        self.data.setdefault("chat", [])

    def save(self) -> None:
        with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                json.dumps(self.data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )


store = JsonStore()
