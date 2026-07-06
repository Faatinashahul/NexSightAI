"""Ingest data straight from a URL or API endpoint.

Fetches the resource server-side, detects its format, and runs it through the
normal ingestion pipeline — so a live NYC-Open-Data / API URL becomes a warehouse
table. Re-running with the same source_id refreshes that table (live update).

The fetcher is injected so this is testable offline and swappable (httpx now,
a background worker later for big/slow endpoints).
"""
from __future__ import annotations

from typing import Callable, Protocol

from app.application.ingestion_service import IngestionService
from app.domain.ingestion import IngestionJob, SourceType


class Fetched:
    def __init__(self, data: bytes, content_type: str | None, filename: str):
        self.data, self.content_type, self.filename = data, content_type, filename


class UrlFetcher(Protocol):
    def __call__(self, url: str) -> Fetched: ...


class UrlIngestionError(Exception):
    pass


def _detect(url: str, content_type: str | None) -> SourceType:
    u = url.lower().split("?")[0]
    ct = (content_type or "").lower()
    if u.endswith((".csv",)) or "csv" in ct:
        return SourceType.csv
    if u.endswith((".tsv",)) or "tab-separated" in ct:
        return SourceType.tsv
    if u.endswith((".parquet", ".pq")):
        return SourceType.parquet
    if u.endswith((".xlsx", ".xls")) or "spreadsheet" in ct:
        return SourceType.excel
    if u.endswith((".json", ".ndjson", ".geojson")) or "json" in ct:
        return SourceType.json
    return SourceType.json  # APIs default to JSON


class UrlIngestionService:
    def __init__(self, ingestion: IngestionService, fetch: UrlFetcher):
        self._ingest = ingestion
        self._fetch = fetch

    def ingest_url(self, *, org_id: str, name: str, url: str,
                   source_id: str | None = None) -> IngestionJob:
        if not url.lower().startswith(("http://", "https://")):
            raise UrlIngestionError("URL must start with http:// or https://")
        try:
            got = self._fetch(url)
        except Exception as exc:  # noqa: BLE001
            raise UrlIngestionError(f"Couldn't fetch that URL: {exc}")
        source_type = _detect(url, got.content_type)
        return self._ingest.ingest_file(
            org_id=org_id, name=name, source_type=source_type,
            filename=got.filename, data=got.data, content_type=got.content_type,
            replace_source_id=source_id, origin="url", source_url=url)


def httpx_fetcher(timeout: float = 30.0) -> Callable[[str], Fetched]:
    """Real fetcher used in the app (kept out of the service for testability)."""
    import httpx

    def fetch(url: str) -> Fetched:
        resp = httpx.get(url, timeout=timeout, follow_redirects=True)
        resp.raise_for_status()
        name = url.split("?")[0].rstrip("/").rsplit("/", 1)[-1] or "download"
        return Fetched(resp.content, resp.headers.get("content-type"), name)

    return fetch
