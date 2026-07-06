"""Port: file storage.

Stores raw uploads and staged artifacts. Adapters: LocalFileStorage (Phase 1,
./var/storage), GCSFileStorage (Phase 2). `key` is a logical path like
"raw/<org>/<ds>/file.csv"; the adapter maps it to a filesystem path or a
gs:// object and returns the resolved URI.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from app.domain import StoredObject


class FileStorage(ABC):
    @abstractmethod
    def upload(self, key: str, data: bytes, content_type: str | None = None) -> StoredObject:
        """Store bytes under `key`; return a reference (URI + size)."""

    @abstractmethod
    def read(self, uri: str) -> bytes:
        """Read back bytes previously stored (by URI or key)."""

    @abstractmethod
    def exists(self, uri: str) -> bool:
        """True if the object exists."""
