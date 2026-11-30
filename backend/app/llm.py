"""Thin adapter over any OpenAI-compatible chat API (Gemini, Groq, OpenRouter, vLLM ...).

Why not LiteLLM: it pulls ~100 MB of deps; on a 512 MB Render instance every MB counts and
all target providers speak the OpenAI wire format anyway. Provider swap = env change.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Protocol, TypeVar

import httpx
import structlog
from pydantic import BaseModel, ValidationError

from .config import Settings, get_settings
from .models import Usage

log = structlog.get_logger()
T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    pass


class LLMClient(Protocol):
    async def complete_json(
        self, system: str, user: str, schema: type[T], *, fast: bool = False
    ) -> tuple[T, Usage]: ...

    async def stream_text(
        self, system: str, user: str, on_token: Callable[[str], Awaitable[None]]
    ) -> tuple[str, Usage]: ...


def _is_daily_quota(body: str) -> bool:
    return bool(re.search(r"per ?day|PerDay|RPD", body, re.I))


def _retry_delay(body: str, default: float, cap: float = 30.0) -> float:
    """Honour the provider's RetryInfo (e.g. "retryDelay": "23s") for per-minute limits."""
    m = re.search(r'"retryDelay"\s*:\s*"(\d+(?:\.\d+)?)s"', body)
    return min(float(m.group(1)) + 1, cap) if m else default


def _quota_message(body: str) -> str:
    m = re.search(r'"message"\s*:\s*"([^"]{0,300})', body)
    return m.group(1) if m else body[:200]


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def _extract_json(text: str) -> str:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        return fence.group(1).strip()
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if start != -1 and end != -1 else text


class OpenAICompatLLM:
    def __init__(self, settings: Settings | None = None):
        self.s = settings or get_settings()
        self._client = httpx.AsyncClient(timeout=self.s.llm_timeout_s)

    def _endpoints(self, fast: bool) -> list[tuple[str, str, str]]:
        primary = (self.s.llm_base_url, self.s.llm_api_key, self.s.fast_model if fast else self.s.llm_model)
        eps = [primary]
        if self.s.llm_fallback_model and self.s.llm_fallback_model != primary[2]:
            eps.append(
                (
                    self.s.llm_fallback_base_url or self.s.llm_base_url,
                    self.s.llm_fallback_api_key or self.s.llm_api_key,
                    self.s.llm_fallback_model,
                )
            )
        return eps

    def _usage(self, data: dict | None, prompt: str, completion: str) -> Usage:
        u = (data or {}).get("usage") or {}
        pt = u.get("prompt_tokens") or _estimate_tokens(prompt)
        ct = u.get("completion_tokens") or _estimate_tokens(completion)
        cost = pt / 1e6 * self.s.llm_price_in + ct / 1e6 * self.s.llm_price_out
        return Usage(prompt_tokens=pt, completion_tokens=ct, llm_calls=1, cost_usd=round(cost, 6))

    async def _post(self, body: dict, fast: bool) -> dict:
        if not self.s.llm_api_key:
            raise LLMError("LLM_API_KEY / GEMINI_API_KEY is not configured")
        last: Exception | None = None
        for base, key, model in self._endpoints(fast):
            for attempt in range(3):
                try:
                    r = await self._client.post(
                        f"{base.rstrip('/')}/chat/completions",
                        headers={"Authorization": f"Bearer {key}"},
                        json={**body, "model": model},
                    )
                    if r.status_code == 429:
                        last = LLMError(f"429: {_quota_message(r.text)}")
                        if _is_daily_quota(r.text):  # waiting won't help: try the fallback model
                            log.warning("llm_daily_quota", model=model)
                            break
                        await asyncio.sleep(_retry_delay(r.text, default=5 * (attempt + 1)))
                        continue
                    if r.status_code in (500, 502, 503, 504):
                        last = LLMError(f"{r.status_code}: {r.text[:200]}")
                        await asyncio.sleep(2 * (attempt + 1))
                        continue
                    r.raise_for_status()
                    return r.json()
                except httpx.HTTPError as e:
                    last = e
                    log.warning("llm_http_error", model=model, error=str(e)[:200])
            log.warning("llm_endpoint_failed", model=model)
        raise LLMError(f"all LLM endpoints failed: {last}")

    async def complete_json(self, system: str, user: str, schema: type[T], *, fast: bool = False) -> tuple[T, Usage]:
        schema_hint = json.dumps(schema.model_json_schema(), separators=(",", ":"))
        sys = f"{system}\n\nRespond with ONLY a JSON object matching this JSON Schema:\n{schema_hint}"
        messages = [{"role": "system", "content": sys}, {"role": "user", "content": user}]
        total = Usage()
        for _ in range(2):
            data = await self._post(
                {"messages": messages, "temperature": 0.1, "response_format": {"type": "json_object"}},
                fast,
            )
            content = data["choices"][0]["message"].get("content") or ""
            total = total + self._usage(data, sys + user, content)
            try:
                return schema.model_validate_json(_extract_json(content)), total
            except ValidationError as e:
                messages += [
                    {"role": "assistant", "content": content},
                    {"role": "user", "content": f"Invalid JSON for the schema: {e.errors()[:3]}. Fix it."},
                ]
        raise LLMError(f"could not get valid {schema.__name__} from model")

    async def stream_text(
        self, system: str, user: str, on_token: Callable[[str], Awaitable[None]]
    ) -> tuple[str, Usage]:
        if not self.s.llm_api_key:
            raise LLMError("LLM_API_KEY / GEMINI_API_KEY is not configured")
        base, key, model = self._endpoints(False)[0]
        body = {
            "model": model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0.2,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        out: list[str] = []
        usage_data: dict | None = None
        try:
            async with self._client.stream(
                "POST",
                f"{base.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {key}"},
                json=body,
            ) as r:
                r.raise_for_status()
                async for line in _sse_lines(r.aiter_lines()):
                    chunk = json.loads(line)
                    if chunk.get("usage"):
                        usage_data = chunk
                    for ch in chunk.get("choices") or []:
                        delta = (ch.get("delta") or {}).get("content")
                        if delta:
                            out.append(delta)
                            await on_token(delta)
        except httpx.HTTPError as e:
            log.warning("stream_failed_fallback_to_blocking", error=str(e)[:200])
            if out:
                raise LLMError(f"stream interrupted: {e}") from e
            data = await self._post({k: v for k, v in body.items() if k not in ("stream", "stream_options")}, False)
            text = data["choices"][0]["message"].get("content") or ""
            await on_token(text)
            return text, self._usage(data, system + user, text)
        text = "".join(out)
        return text, self._usage(usage_data, system + user, text)


async def _sse_lines(lines: AsyncIterator[str]) -> AsyncIterator[str]:
    async for line in lines:
        if line.startswith("data:"):
            payload = line[5:].strip()
            if payload and payload != "[DONE]":
                yield payload


_llm: LLMClient | None = None


def get_llm() -> LLMClient:
    global _llm
    if _llm is None:
        _llm = OpenAICompatLLM()
    return _llm


def set_llm(client: LLMClient | None) -> None:
    """Test hook."""
    global _llm
    _llm = client
