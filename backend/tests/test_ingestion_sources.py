"""Ingestion pipeline: semi-structured JSON, size limit, and URL/API sources."""
import json

import pytest
from fastapi.testclient import TestClient

from app.application.loaders import read_to_dataframe
from app.application.url_ingestion import Fetched, UrlIngestionError, UrlIngestionService
from app.config.container import Container
from app.config.settings import Settings
from app.domain.ingestion import SourceType
from app.main import app


def _container(tmp_path):
    return Container(Settings(
        env="local", llm_provider="local",
        local_storage_dir=str(tmp_path / "s"), local_semantic_dir=str(tmp_path / "sem"),
        duckdb_path=str(tmp_path / "wh.duckdb")))


def test_nested_json_is_flattened():
    payload = json.dumps([
        {"id": 1, "location": {"ward": "W1", "geo": {"lat": 1.0}}, "tags": ["a", "b"]},
        {"id": 2, "location": {"ward": "W2", "geo": {"lat": 2.0}}, "tags": ["c"]},
    ]).encode()
    df = read_to_dataframe(SourceType.json, payload)
    assert "location.ward" in df.columns          # nested object -> dotted column
    assert "location.geo.lat" in df.columns        # deeply nested
    assert df["location.ward"].tolist() == ["W1", "W2"]
    assert isinstance(df["tags"].iloc[0], str)     # nested list -> JSON string


def test_json_wrapper_key_is_unwrapped():
    payload = json.dumps({"results": [{"a": 1}, {"a": 2}]}).encode()
    df = read_to_dataframe(SourceType.json, payload)
    assert df["a"].tolist() == [1, 2]


def test_upload_over_limit_is_rejected(tmp_path, monkeypatch):
    c = _container(tmp_path)
    c._s.max_upload_mb = 1
    app.dependency_overrides = {}
    from app.config.container import get_container
    app.dependency_overrides[get_container] = lambda: c
    client = TestClient(app)
    big = b"col\n" + b"x\n" * (1024 * 1024)        # ~2 MB > 1 MB limit
    r = client.post("/v1/ingestion/files", data={"name": "big"},
                    files={"file": ("big.csv", big, "text/csv")})
    app.dependency_overrides = {}
    assert r.status_code == 413
    assert "Cloud Storage" in r.json()["detail"]


def test_url_ingestion_loads_from_a_fake_endpoint(tmp_path):
    c = _container(tmp_path)
    csv = b"ward,cost\nW1,100\nW2,200\n"
    svc = UrlIngestionService(c.ingestion_service,
                              lambda url: Fetched(csv, "text/csv", "d.csv"))
    job = svc.ingest_url(org_id="local", name="live", url="https://x.test/d.csv")
    assert job.status == "completed"
    ds = c.records.get_data_source("local", job.data_source_id)
    assert c.warehouse.query(f'SELECT SUM(cost) AS t FROM "{ds.table}"').rows[0]["t"] == 300


def test_url_refresh_reuses_same_source(tmp_path):
    c = _container(tmp_path)
    fetch = {"body": b"ward,cost\nW1,100\n"}
    svc = UrlIngestionService(c.ingestion_service,
                              lambda url: Fetched(fetch["body"], "text/csv", "d.csv"))
    j1 = svc.ingest_url(org_id="local", name="live", url="https://x.test/d.csv")
    fetch["body"] = b"ward,cost\nW1,100\nW2,200\nW3,300\n"     # endpoint updated
    j2 = svc.ingest_url(org_id="local", name="live", url="https://x.test/d.csv",
                        source_id=j1.data_source_id)
    assert j2.data_source_id == j1.data_source_id             # same table refreshed
    ds = c.records.get_data_source("local", j2.data_source_id)
    assert c.warehouse.query(f'SELECT COUNT(*) AS n FROM "{ds.table}"').rows[0]["n"] == 3


def test_url_rejects_non_http():
    svc = UrlIngestionService(None, lambda url: Fetched(b"", None, "x"))
    with pytest.raises(UrlIngestionError):
        svc.ingest_url(org_id="local", name="x", url="ftp://nope")
