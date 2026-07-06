"""End-to-end ingestion tests, fully offline (local adapters).

Proves the headline claim: an uploaded CSV is validated and lands queryable in
the warehouse, reached through the same ports BigQuery will implement.
"""
import io

import pandas as pd
import pytest

from app.config.container import Container
from app.config.settings import Settings
from app.domain.ingestion import JobStatus, SourceType


def _container(tmp_path) -> Container:
    return Container(Settings(
        env="local",
        local_storage_dir=str(tmp_path / "storage"),
        local_semantic_dir=str(tmp_path / "sem"),
        duckdb_path=str(tmp_path / "wh.duckdb"),
    ))


CSV = (b"Ward,Repair Cost,Reported On\n"
       b"W1,100,2024-01-01\n"
       b"W2,200,2024-02-01\n"
       b"W1,50,2024-03-01\n")


def test_csv_ingest_lands_queryable_in_warehouse(tmp_path):
    c = _container(tmp_path)
    job = c.ingestion_service.ingest_file(
        org_id="local", name="Complaints", source_type=SourceType.csv,
        filename="complaints.csv", data=CSV, content_type="text/csv")

    assert job.status is JobStatus.completed
    assert job.report.passed and job.report.row_count == 3

    ds = c.records.get_data_source("local", job.data_source_id)
    assert ds.row_count == 3
    # columns were normalized to warehouse-safe names
    cols = {col.name for col in job.report.columns}
    assert {"ward", "repair_cost", "reported_on"} <= cols

    # query the loaded table THROUGH the warehouse port — no AI, deterministic
    res = c.warehouse.query(
        f'SELECT ward, SUM(repair_cost) AS total FROM "{ds.table}" '
        f'GROUP BY ward ORDER BY ward')
    assert res.rows == [{"ward": "W1", "total": 150}, {"ward": "W2", "total": 200}]


def test_header_only_csv_fails_validation_and_does_not_load(tmp_path):
    c = _container(tmp_path)
    job = c.ingestion_service.ingest_file(
        org_id="local", name="Empty", source_type=SourceType.csv,
        filename="empty.csv", data=b"a,b,c\n", content_type="text/csv")
    assert job.status is JobStatus.failed
    assert job.report is not None and not job.report.passed
    ds = c.records.get_data_source("local", job.data_source_id)
    assert ds.table is None  # nothing reached the warehouse


def test_excel_ingest(tmp_path):
    buf = io.BytesIO()
    pd.DataFrame({"region": ["N", "S"], "sales": [10, 20]}).to_excel(buf, index=False)
    c = _container(tmp_path)
    job = c.ingestion_service.ingest_file(
        org_id="local", name="Sales", source_type=SourceType.excel,
        filename="sales.xlsx", data=buf.getvalue())
    assert job.status is JobStatus.completed
    ds = c.records.get_data_source("local", job.data_source_id)
    res = c.warehouse.query(f'SELECT SUM(sales) AS s FROM "{ds.table}"')
    assert res.rows[0]["s"] == 30


# --- HTTP layer ---

@pytest.fixture
def client(tmp_path):
    from fastapi.testclient import TestClient
    from app.config.container import get_container
    from app.main import app

    c = _container(tmp_path)
    app.dependency_overrides[get_container] = lambda: c
    yield TestClient(app), c
    app.dependency_overrides.clear()


def test_api_upload_then_preview(client):
    http, _ = client
    resp = http.post("/v1/ingestion/files",
                     data={"name": "Complaints"},
                     files={"file": ("complaints.csv", CSV, "text/csv")})
    assert resp.status_code == 200
    job = resp.json()
    assert job["status"] == "completed"

    ds_id = job["data_source_id"]
    preview = http.get(f"/v1/data-sources/{ds_id}/preview?limit=5").json()
    assert preview["returned"] == 3
    assert set(preview["columns"]) == {"ward", "repair_cost", "reported_on"}
