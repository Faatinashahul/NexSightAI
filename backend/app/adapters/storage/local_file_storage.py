"""Phase 1 adapter: local filesystem storage."""
from __future__ import annotations

from pathlib import Path

from app.domain import StoredObject
from app.ports import FileStorage


class LocalFileStorage(FileStorage):
    def __init__(self, base_dir: str):
        self._base = Path(base_dir).resolve()
        self._base.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        # treat both raw keys and file:// URIs uniformly
        key = key.removeprefix("file://")
        p = (self._base / key).resolve()
        if not str(p).startswith(str(self._base)):
            raise ValueError(f"Path escapes storage root: {key!r}")
        return p

    def upload(self, key: str, data: bytes, content_type: str | None = None) -> StoredObject:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return StoredObject(uri=f"file://{path}", size_bytes=len(data))

    def read(self, uri: str) -> bytes:
        return self._path(uri).read_bytes()

    def exists(self, uri: str) -> bool:
        return self._path(uri).exists()
