"""LLM access. Groq is used first, Anthropic second, otherwise the template memo is used."""
import json
import re
import time
from typing import Optional

import httpx

from .config import settings

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


class LLMError(Exception):
    pass


def active_model() -> Optional[str]:
    if settings.groq_api_key:
        return settings.groq_model
    if settings.anthropic_api_key:
        return settings.anthropic_model
    return None


def extract_json(text: str) -> dict:
    """Parse JSON from an LLM reply, with or without markdown fences or extra words."""
    candidates = [text]
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if fence:
        candidates.append(fence.group(1))
    braces = re.search(r"\{[\s\S]*\}", text)
    if braces:
        candidates.append(braces.group(0))
    for c in candidates:
        try:
            value = json.loads(c.strip())
            if isinstance(value, dict):
                return value
        except json.JSONDecodeError:
            continue
    raise ValueError("Could not extract valid JSON from the model reply")


def _retry_delay(response: httpx.Response, attempt: int) -> float:
    try:
        return float(response.headers.get("retry-after", ""))
    except ValueError:
        return 2.0 ** (attempt + 1)


def _groq(system: str, user: str, model: str) -> str:
    body = {"model": model, "temperature": 0.2, "max_completion_tokens": 4000,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if "gpt-oss" in model:
        body["reasoning_effort"] = "low"          # keeps within the free tier's token limit
    for attempt in range(3):
        r = httpx.post(GROQ_URL, headers={"Authorization": f"Bearer {settings.groq_api_key}"},
                       json=body, timeout=60)
        if r.status_code == 429 and attempt < 2:  # rate limit: wait if the wait is short
            delay = _retry_delay(r, attempt)
            if delay <= 30:
                time.sleep(delay)
                continue
        break
    if r.status_code != 200:
        raise LLMError(f"Groq returned HTTP {r.status_code}")
    return r.json()["choices"][0]["message"]["content"]


def complete(system: str, user: str, fast: bool = False) -> str:
    """One JSON reply from the model. fast=True uses the smaller Groq model for simple labelling."""
    if settings.groq_api_key:
        return _groq(system, user, settings.groq_fast_model if fast else settings.groq_model)

    import anthropic

    client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
    msg = client.messages.create(model=settings.anthropic_model, max_tokens=4000, system=system,
                                 messages=[{"role": "user", "content": user}])
    return "".join(b.text for b in msg.content if b.type == "text")
