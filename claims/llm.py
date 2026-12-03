"""Client LLM compatible OpenAI : Groq, Ollama (local), OpenAI, Azure via passerelle...

Configuration : LLM_BASE_URL, LLM_API_KEY, LLM_MODEL.
"""
import os
from typing import Protocol


class LLM(Protocol):
    def __call__(self, system: str, user: str) -> str: ...


class OpenAICompatible:
    def __init__(self, model: str | None = None):
        from openai import OpenAI

        self.client = OpenAI(base_url=os.getenv("LLM_BASE_URL") or None, api_key=os.getenv("LLM_API_KEY", "ollama"))
        self.model = model or os.getenv("LLM_MODEL", "llama-3.3-70b-versatile")
        self.tokens = 0

    def __call__(self, system: str, user: str) -> str:
        r = self.client.chat.completions.create(
            model=self.model, temperature=0,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        )
        self.tokens += r.usage.total_tokens if r.usage else 0
        return r.choices[0].message.content or ""
