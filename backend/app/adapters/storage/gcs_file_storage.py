"""Phase 2 adapter: Google Cloud Storage. Lazy-imports the SDK so Phase 1 runs
without google-cloud-storage installed."""
from __future__ import annotations

from app.domain import StoredObject
from app.ports import FileStorage


class GCSFileStorage(FileStorage):
    def __init__(self, project: str, bucket: str):
        from google.cloud import storage  # lazy
        self._client = storage.Client(project=project)
        self._bucket = self._client.bucket(bucket)
        self._bucket_name = bucket

    def _key(self, uri: str) -> str:
        prefix = f"gs://{self._bucket_name}/"
        return uri[len(prefix):] if uri.startswith(prefix) else uri

    def upload(self, key: str, data: bytes, content_type: str | None = None) -> StoredObject:
        blob = self._bucket.blob(self._key(key))
        blob.upload_from_string(data, content_type=content_type)
        return StoredObject(uri=f"gs://{self._bucket_name}/{self._key(key)}",
                            size_bytes=len(data))

    def read(self, uri: str) -> bytes:
        return self._bucket.blob(self._key(uri)).download_as_bytes()

    def exists(self, uri: str) -> bool:
        return self._bucket.blob(self._key(uri)).exists()
