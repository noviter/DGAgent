from __future__ import annotations

from typing import Any, Protocol, TypeVar

import httpx
from pydantic import BaseModel

from backend.app.core.config import Settings


SchemaT = TypeVar("SchemaT", bound=BaseModel)


class LLMProvider(Protocol):
    async def parse_structured(self, messages: list[dict[str, str]], schema: type[SchemaT]) -> SchemaT: ...

    async def summarize_evidence(self, messages: list[dict[str, str]]) -> str: ...

    async def health_check(self) -> dict[str, Any]: ...


class OpenAICompatibleProvider:
    """Vendor-neutral adapter for OpenAI-compatible Chat Completions endpoints."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def parse_structured(self, messages: list[dict[str, str]], schema: type[SchemaT]) -> SchemaT:
        if not self.settings.openai_api_key:
            raise RuntimeError("模型未配置；调用方应使用确定性降级解析")
        payload = await self._post(
            messages,
            response_format={
                "type": "json_schema",
                "json_schema": {"name": schema.__name__, "strict": True, "schema": schema.model_json_schema()},
            },
        )
        content = payload["choices"][0]["message"]["content"]
        return schema.model_validate_json(content)

    async def summarize_evidence(self, messages: list[dict[str, str]]) -> str:
        payload = await self._post(messages)
        return str(payload["choices"][0]["message"]["content"]).strip()

    async def health_check(self) -> dict[str, Any]:
        if not self.settings.openai_api_key:
            return {"enabled": False, "ok": False, "mode": "deterministic_fallback"}
        try:
            await self._post([{"role": "user", "content": "只回复 OK"}], max_tokens=8)
            return {"enabled": True, "ok": True, "model": self.settings.openai_model}
        except Exception as exc:  # pragma: no cover - external service
            return {"enabled": True, "ok": False, "error": str(exc)}

    async def _post(self, messages: list[dict[str, str]], **extra: Any) -> dict[str, Any]:
        payload: dict[str, Any] = {"model": self.settings.openai_model, "messages": messages, "temperature": 0, **extra}
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                f"{self.settings.openai_base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.settings.openai_api_key}"},
                json=payload,
            )
        response.raise_for_status()
        return response.json()
