"""Phase 1 adapter: local LLM via an OpenAI-compatible endpoint.

Works with Ollama (`/v1/chat/completions` on http://localhost:11434/v1) or any
OpenAI-compatible local server. Same `LLMProvider` contract as GeminiProvider.
"""
from __future__ import annotations

import httpx

from app.domain import LLMResult
from app.ports import LLMProvider


class LocalLLMProvider(LLMProvider):
    def __init__(self, base_url: str, model: str, api_key: str = "not-needed",
                 timeout: float = 120.0):
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._model = model
        self._key = api_key
        self._timeout = timeout

    def generate(self, prompt: str, *, system: str | None = None,
                 temperature: float = 0.2, max_tokens: int = 2048,
                 json_mode: bool = False) -> LLMResult:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        body: dict = {"model": self._model, "messages": messages,
                      "temperature": temperature, "max_tokens": max_tokens}
        if json_mode:
            body["response_format"] = {"type": "json_object"}

        resp = httpx.post(self._url, json=body, timeout=self._timeout,
                          headers={"Authorization": f"Bearer {self._key}"})
        resp.raise_for_status()
        data = resp.json()
        text = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        return LLMResult(
            text=text, model=self._model,
            input_tokens=usage.get("prompt_tokens"),
            output_tokens=usage.get("completion_tokens"),
            raw=data,
        )
