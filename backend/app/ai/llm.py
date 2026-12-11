"""Gemini REST transport. Keys, prompts and provider error bodies are never logged."""
import logging
import os
import re
from collections.abc import Callable
from dataclasses import dataclass
import httpx
from ..config import settings

log = logging.getLogger("relevo.ai")

def clean_text(text: str) -> str:
    return text.replace("\u2014", "-").replace("\u2013", "-").strip()

@dataclass
class AIResult:
    text: str
    mode: str
    model: str | None = None
    error: str | None = None

def error_code(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        return {400: "ai.bad_request", 401: "ai.auth", 403: "ai.auth", 429: "ai.rate_limit"}.get(exc.response.status_code, "ai.api_error")
    if isinstance(exc, httpx.RequestError):
        return "ai.connection"
    return str(exc) if str(exc).startswith("ai.") else "ai.unavailable"

async def generate(system: str, contents: list[dict], tools: list[dict] | None = None, max_tokens: int = 4000,
                   response_schema: dict | None = None) -> dict:
    key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not key:
        raise RuntimeError("ai.auth")
    if not re.fullmatch(r"[a-zA-Z0-9._-]+", settings.ai_model):
        raise RuntimeError("ai.bad_request")
    body = {"systemInstruction": {"parts": [{"text": system}]}, "contents": contents,
            "generationConfig": {"maxOutputTokens": max_tokens}}
    if response_schema:
        body["generationConfig"].update({"responseMimeType": "application/json", "responseJsonSchema": response_schema})
    if tools:
        body["tools"] = [{"functionDeclarations": [
            {"name": t["name"], "description": t["description"], "parametersJsonSchema": t["input_schema"]} for t in tools]}]
    async with httpx.AsyncClient(timeout=settings.ai_timeout_seconds, follow_redirects=False) as client:
        response = await client.post(f"https://generativelanguage.googleapis.com/v1beta/models/{settings.ai_model}:generateContent",
                                     headers={"x-goog-api-key": key}, json=body)
        response.raise_for_status()
        data = response.json()
    candidates = data.get("candidates", [])
    if not candidates:
        raise RuntimeError("ai.refusal" if data.get("promptFeedback", {}).get("blockReason") else "ai.empty")
    candidate = candidates[0]
    if candidate.get("finishReason") not in (None, "STOP", "MAX_TOKENS"):
        raise RuntimeError("ai.refusal")
    if candidate.get("finishReason") == "MAX_TOKENS":
        raise RuntimeError("ai.incomplete")
    return candidate.get("content", {})

async def complete(system: str, prompt: str, demo: Callable[[], str], max_tokens: int = 4000) -> AIResult:
    if not settings.ai_live:
        return AIResult(text=clean_text(demo()), mode="demo")
    try:
        content = await generate(system, [{"role": "user", "parts": [{"text": prompt}]}], max_tokens=max_tokens)
        text = "".join(p.get("text", "") for p in content.get("parts", []) if not p.get("thought"))
        if not text.strip():
            raise RuntimeError("ai.empty")
        return AIResult(text=clean_text(text), mode="live", model=settings.ai_model)
    except Exception as exc:
        code = error_code(exc)
        log.warning("Gemini call failed: %s", code)
        return AIResult(text=clean_text(demo()), mode="demo", error=code)

def ai_status() -> dict:
    return {"provider": "gemini", "mode": "live" if settings.ai_live else "demo", "setting": settings.ai_mode_setting,
            "model": settings.ai_model if settings.ai_live else None}
