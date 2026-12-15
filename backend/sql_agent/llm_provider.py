from __future__ import annotations

import json
import re
from typing import Literal, Protocol

import httpx
from pydantic import BaseModel

from backend.core.contracts import ClarificationPrompt


class LLMDecision(BaseModel):
    action: Literal["sql", "clarify"] = "sql"
    sql: str | None = None
    explanation: str | None = None
    clarification: ClarificationPrompt | None = None


class LLMProvider(Protocol):
    async def generate_decision(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> LLMDecision: ...


class OpenAICompatibleProvider:
    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str = "not-required",
        timeout_s: float = 30.0,
        temperature: float = 0.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._api_key = api_key
        self._timeout_s = timeout_s
        self._temperature = temperature

    async def generate_decision(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> LLMDecision:
        payload = {
            "model": self._model,
            "temperature": self._temperature,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

        async with httpx.AsyncClient(timeout=self._timeout_s) as client:
            resp = await client.post(
                f"{self._base_url}/chat/completions",
                headers=headers,
                json=payload,
            )
            resp.raise_for_status()
            raw_content = resp.json()["choices"][0]["message"]["content"]

        return self._parse_decision(raw_content)

    @staticmethod
    def _parse_decision(raw: str) -> LLMDecision:
        cleaned = raw.strip()
        fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
        if fence:
            cleaned = fence.group(1)

        data = json.loads(cleaned)
        if data.get("sql"):
            sql_fence = re.search(r"```(?:sql)?\s*(.*?)\s*```", data["sql"], re.DOTALL)
            if sql_fence:
                data["sql"] = sql_fence.group(1).strip()
        return LLMDecision.model_validate(data)
