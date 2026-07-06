"""Port: semantic store.

Holds the AI-derived semantic knowledge per dataset (measures, dimensions,
joins, business meaning). Adapters: JSONSemanticStore (Phase 1, file-backed),
FirestoreSemanticStore (Phase 2). The value is a plain dict so the port stays
independent of the DSL model — callers serialize their Pydantic model to dict.
"""
from __future__ import annotations

from abc import ABC, abstractmethod


class SemanticStore(ABC):
    @abstractmethod
    def save_semantic(self, dataset_id: str, semantic_obj: dict) -> None:
        """Persist (overwrite) the semantic knowledge object for a dataset."""

    @abstractmethod
    def get_semantic(self, dataset_id: str) -> dict | None:
        """Return the semantic object, or None if none has been stored yet."""

    @abstractmethod
    def list_datasets(self) -> list[str]:
        """Return dataset ids that have stored semantics (for retrieval/RAG)."""
