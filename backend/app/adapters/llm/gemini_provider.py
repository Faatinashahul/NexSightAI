"""Gemini adapter (Google Gen AI SDK). One adapter, two backends:

  - API key  : genai.Client(api_key=...)              — used locally
  - Vertex AI: genai.Client(vertexai=True, project=…) — used in the cloud, with ADC
                                                         and advanced models

Both speak the identical SDK surface, so the agent code is unchanged either way.
Lazy-imports the SDK so it loads only when this provider is selected.
"""
from __future__ import annotations

from app.domain import LLMResult
from app.ports import LLMProvider


class GeminiProvider(LLMProvider):
    def __init__(self, model: str, *, api_key: str | None = None,
                 use_vertex: bool = False, project: str | None = None,
                 location: str | None = None):
        from google import genai  # lazy
        if use_vertex:
            self._client = genai.Client(vertexai=True, project=project, location=location)
        else:
            if not api_key:
                raise ValueError("gemini api_key is required when use_vertex is False")
            self._client = genai.Client(api_key=api_key)
        self._model = model

    def generate(self, prompt: str, *, system: str | None = None,
                 temperature: float = 0.2, max_tokens: int = 2048,
                 json_mode: bool = False) -> LLMResult:
        from google.genai import types  # lazy
        config = types.GenerateContentConfig(
            system_instruction=system,
            temperature=temperature,
            max_output_tokens=max_tokens,
            response_mime_type="application/json" if json_mode else "text/plain",
        )
        resp = self._client.models.generate_content(
            model=self._model, contents=prompt, config=config)
        if not resp.text:
            # Empty text usually means the response was truncated before
            # producing visible output (max_tokens too low for the request —
            # e.g. describing every column of a wide real-world table) or was
            # safety-blocked. Surface the reason so callers see something
            # actionable instead of a bare "'NoneType' has no attribute" error.
            reason = None
            candidates = getattr(resp, "candidates", None) or []
            if candidates:
                reason = getattr(candidates[0], "finish_reason", None)
            raise ValueError(
                f"Gemini returned no text (finish_reason={reason}); "
                "the prompt/response likely needs a larger max_tokens, "
                "or the response was blocked.")
        usage = getattr(resp, "usage_metadata", None)
        return LLMResult(
            text=resp.text,
            model=self._model,
            input_tokens=getattr(usage, "prompt_token_count", None),
            output_tokens=getattr(usage, "candidates_token_count", None),
        )
