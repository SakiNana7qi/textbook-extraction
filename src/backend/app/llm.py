from __future__ import annotations

import json
from typing import Any

import httpx

from .config import settings


class LLMClient:
    def __init__(self) -> None:
        self.timeout = httpx.Timeout(90.0)

    async def chat_json(self, system: str, user: str) -> Any:
        text = await self.chat(system, user, temperature=0.1)
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end == -1:
            start = text.find("[")
            end = text.rfind("]")
        if start == -1 or end == -1:
            raise ValueError(f"LLM did not return JSON: {text[:500]}")
        return json.loads(text[start : end + 1])

    async def chat(self, system: str, user: str, temperature: float = 0.2) -> str:
        settings.require_llm()
        payload = {
            "model": settings.llm_model,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                settings.chat_url,
                headers=self._headers(settings.llm_api_key),
                json=payload,
            )
            response.raise_for_status()
            data = response.json()
        return data["choices"][0]["message"]["content"]

    async def embed(self, inputs: list[str]) -> list[list[float]]:
        settings.require_embedding()
        payload = {"model": settings.embedding_model, "input": inputs}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                settings.embeddings_url,
                headers=self._headers(settings.embedding_api_key),
                json=payload,
            )
            response.raise_for_status()
            data = response.json()
        return [item["embedding"] for item in data["data"]]

    def _headers(self, api_key: str) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }


llm = LLMClient()
