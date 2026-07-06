"""Phase 2 adapter: Firestore semantic store. Same contract as JSONSemanticStore."""
from __future__ import annotations

from app.ports import SemanticStore


class FirestoreSemanticStore(SemanticStore):
    def __init__(self, project: str, collection: str = "semantics"):
        from google.cloud import firestore  # lazy
        self._db = firestore.Client(project=project)
        self._col = collection

    def save_semantic(self, dataset_id: str, semantic_obj: dict) -> None:
        self._db.collection(self._col).document(dataset_id).set(semantic_obj)

    def get_semantic(self, dataset_id: str) -> dict | None:
        doc = self._db.collection(self._col).document(dataset_id).get()
        return doc.to_dict() if doc.exists else None

    def list_datasets(self) -> list[str]:
        return [d.id for d in self._db.collection(self._col).stream()]
