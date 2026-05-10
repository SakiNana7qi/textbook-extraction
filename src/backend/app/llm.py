from __future__ import annotations

import json
import time
from typing import Any

import httpx

from .config import settings
from .store import store


class LLMClient:
    def __init__(self) -> None:
        self.timeout = httpx.Timeout(120.0)

    async def chat_json(
        self,
        system: str,
        user: str,
        model: str | None = None,
        thinking: bool | None = None,
        max_tokens: int | None = None,
        json_mode: bool = False,
    ) -> Any:
        text = await self.chat(
            system,
            user,
            temperature=0.1,
            model=model,
            thinking=thinking,
            max_tokens=max_tokens,
            json_mode=json_mode,
        )
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end == -1:
            start = text.find("[")
            end = text.rfind("]")
        if start == -1 or end == -1:
            raise ValueError(f"LLM did not return JSON: {text[:500]}")
        return json.loads(text[start : end + 1])

    async def chat(
        self,
        system: str,
        user: str,
        temperature: float = 0.2,
        model: str | None = None,
        thinking: bool | None = None,
        max_tokens: int | None = None,
        json_mode: bool = False,
    ) -> str:
        settings.require_llm()
        selected_model = model or settings.llm_model
        payload: dict[str, Any] = {
            "model": selected_model,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        if thinking is not None:
            payload["thinking"] = {"type": "enabled" if thinking else "disabled"}
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        started = time.perf_counter()
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                settings.chat_url,
                headers=self._headers(settings.llm_api_key),
                json=payload,
            )
            response.raise_for_status()
            data = response.json()
        self._record_usage("chat", selected_model, started, data.get("usage"))
        return data["choices"][0]["message"]["content"]

    async def embed(self, inputs: list[str]) -> list[list[float]]:
        settings.require_embedding()
        payload = {"model": settings.embedding_model, "input": inputs}
        started = time.perf_counter()
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                settings.embeddings_url,
                headers=self._headers(settings.embedding_api_key),
                json=payload,
            )
            response.raise_for_status()
            data = response.json()
        self._record_usage("embedding", settings.embedding_model, started, data.get("usage"))
        return [item["embedding"] for item in data["data"]]

    def _headers(self, api_key: str) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

    def _record_usage(self, kind: str, model: str, started: float, usage: dict[str, Any] | None) -> None:
        stats = store.data.setdefault("usage", {"calls": [], "summary": {}})
        elapsed = round(time.perf_counter() - started, 3)
        record = {"kind": kind, "model": model, "elapsed_seconds": elapsed, "usage": usage or {}}
        stats["calls"].append(record)
        stats["calls"] = stats["calls"][-200:]
        summary = stats.setdefault("summary", {})
        key = f"{kind}:{model}"
        bucket = summary.setdefault(key, {"calls": 0, "elapsed_seconds": 0.0, "tokens": 0})
        bucket["calls"] += 1
        bucket["elapsed_seconds"] = round(bucket["elapsed_seconds"] + elapsed, 3)
        if usage:
            bucket["tokens"] += int(usage.get("total_tokens", 0) or 0)
        store.save()


llm = LLMClient()
