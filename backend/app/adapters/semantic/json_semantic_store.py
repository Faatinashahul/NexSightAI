"""Phase 1 adapter: JSON file-backed semantic store.

One JSON file per dataset under a base directory. Same contract as the Firestore
adapter that replaces it in Phase 2.
"""
from __future__ import annotations

import json
from pathlib import Path

from app.ports import SemanticStore


class JSONSemanticStore(SemanticStore):
    def __init__(self, base_dir: str):
        self._base = Path(base_dir).resolve()
        self._base.mkdir(parents=True, exist_ok=True)

    def _path(self, dataset_id: str) -> Path:
        if not dataset_id.replace("_", "").replace("-", "").isalnum():
            raise ValueError(f"Unsafe dataset id: {dataset_id!r}")
        return self._base / f"{dataset_id}.json"

    def save_semantic(self, dataset_id: str, semantic_obj: dict) -> None:
        self._path(dataset_id).write_text(json.dumps(semantic_obj, indent=2, default=str))

    def get_semantic(self, dataset_id: str) -> dict | None:
        p = self._path(dataset_id)
        return json.loads(p.read_text()) if p.exists() else None

    def list_datasets(self) -> list[str]:
        return sorted(p.stem for p in self._base.glob("*.json"))
