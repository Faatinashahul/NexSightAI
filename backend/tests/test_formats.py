"""Multi-format ingestion: JSON, Parquet, and TSV load like CSV."""
import io
import json

import pandas as pd

from app.config.container import Container
from app.config.settings import Settings
from app.domain.ingestion import SourceType


def _container(tmp_path):
    return Container(Settings(
        env="local", llm_provider="local",
        local_storage_dir=str(tmp_path / "s"), local_semantic_dir=str(tmp_path / "sem"),
        duckdb_path=str(tmp_path / "wh.duckdb")))


def test_source_type_from_filename():
    assert SourceType.from_filename("a.json") is SourceType.json
    assert SourceType.from_filename("a.parquet") is SourceType.parquet
    assert SourceType.from_filename("a.tsv") is SourceType.tsv
    assert SourceType.from_filename("a.XLSX") is SourceType.excel


def test_ingest_json_records(tmp_path):
    c = _container(tmp_path)
    data = json.dumps([{"ward": "W1", "cost": 100}, {"ward": "W2", "cost": 200}]).encode()
    job = c.ingestion_service.ingest_file(
        org_id="local", name="j", source_type=SourceType.json, filename="j.json", data=data)
    assert job.status == "completed"
    ds = c.records.get_data_source("local", job.data_source_id)
    rows = c.warehouse.query(f'SELECT SUM(cost) AS t FROM "{ds.table}"').rows
    assert rows[0]["t"] == 300


def test_ingest_parquet(tmp_path):
    c = _container(tmp_path)
    buf = io.BytesIO()
    pd.DataFrame({"ward": ["W1", "W2"], "cost": [10, 20]}).to_parquet(buf)
    job = c.ingestion_service.ingest_file(
        org_id="local", name="p", source_type=SourceType.parquet, filename="p.parquet",
        data=buf.getvalue())
    assert job.status == "completed"
    ds = c.records.get_data_source("local", job.data_source_id)
    assert c.warehouse.query(f'SELECT COUNT(*) AS n FROM "{ds.table}"').rows[0]["n"] == 2


def test_ingest_tsv(tmp_path):
    c = _container(tmp_path)
    data = b"ward\tcost\nW1\t100\nW2\t200\n"
    job = c.ingestion_service.ingest_file(
        org_id="local", name="t", source_type=SourceType.tsv, filename="t.tsv", data=data)
    assert job.status == "completed"
    ds = c.records.get_data_source("local", job.data_source_id)
    assert c.warehouse.query(f'SELECT SUM(cost) AS t FROM "{ds.table}"').rows[0]["t"] == 300
