"""Port: LLM provider.

The single contract every agent uses to reach a model. Adapters: LocalLLMProvider
(Phase 1, e.g. an Ollama / OpenAI-compatible endpoint), GeminiProvider (Phase 2,
Gemini API / Vertex AI). Agents depend only on this — swapping the model is a
config change, not a code change.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from app.domain import LLMResult


class LLMProvider(ABC):
    @abstractmethod
    def generate(
        self,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 2048,
        json_mode: bool = False,
    ) -> LLMResult:
        """Generate a completion. `json_mode` asks the adapter to constrain output
        to valid JSON where the backend supports it (used by the planner/SQL agents)."""
