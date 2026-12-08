"""LLM access. Groq is used first, Anthropic second, otherwise the template memo is used."""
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


def complete(system: str, user: str) -> str:
    if settings.groq_api_key:
        r = httpx.post(
            GROQ_URL,
            headers={"Authorization": f"Bearer {settings.groq_api_key}"},
            json={"model": settings.groq_model, "temperature": 0.2, "max_completion_tokens": 4000,
                  "response_format": {"type": "json_object"},
                  "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]},
            timeout=60,
        )
        if r.status_code != 200:
            raise LLMError(f"Groq returned HTTP {r.status_code}")
        return r.json()["choices"][0]["message"]["content"]

    import anthropic

    client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
    msg = client.messages.create(model=settings.anthropic_model, max_tokens=4000, system=system,
                                 messages=[{"role": "user", "content": user}])
    return "".join(b.text for b in msg.content if b.type == "text")
