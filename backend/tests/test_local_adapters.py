"""Offline tests for the Phase 1 (local) adapters."""
import pytest

from app.adapters.semantic.json_semantic_store import JSONSemanticStore
from app.adapters.storage.local_file_storage import LocalFileStorage
from app.adapters.warehouse.duckdb_warehouse import DuckDBWarehouse
from app.domain import ColumnType, LoadRequest, SourceFormat


def test_local_file_storage_roundtrip(tmp_path):
    fs = LocalFileStorage(str(tmp_path))
    ref = fs.upload("raw/acme/ds1/data.csv", b"a,b\n1,2\n", content_type="text/csv")
    assert ref.size_bytes == 8
    assert fs.exists(ref.uri)
    assert fs.read(ref.uri) == b"a,b\n1,2\n"


def test_local_file_storage_rejects_path_escape(tmp_path):
    fs = LocalFileStorage(str(tmp_path))
    with pytest.raises(ValueError):
        fs.upload("../../etc/passwd", b"x")


def test_json_semantic_store_roundtrip(tmp_path):
    store = JSONSemanticStore(str(tmp_path))
    assert store.get_semantic("ds_1") is None
    store.save_semantic("ds_1", {"tables": {"complaints": {"measures": ["cost"]}}})
    got = store.get_semantic("ds_1")
    assert got["tables"]["complaints"]["measures"] == ["cost"]
    assert store.list_datasets() == ["ds_1"]


def test_duckdb_warehouse_load_query_and_schema(tmp_path):
    csv = tmp_path / "complaints.csv"
    csv.write_text("ward,cost,reported_on\nW1,100,2024-01-01\n"
                   "W2,200,2024-02-01\nW1,50,2024-03-01\n")
    wh = DuckDBWarehouse(str(tmp_path / "wh.duckdb"))

    res = wh.load_data(LoadRequest(table="complaints", source_uri=str(csv),
                                   format=SourceFormat.csv))
    assert res.row_count == 3

    # query through the port — identical call shape DuckDB or BigQuery
    out = wh.query("SELECT ward, SUM(cost) AS total FROM complaints "
                   "GROUP BY ward ORDER BY ward")
    assert out.columns == ["ward", "total"]
    assert out.rows[0] == {"ward": "W1", "total": 150}

    schema = wh.get_schema("complaints")
    assert schema[0].row_count == 3
    by_name = {c.name: c.type for c in schema[0].columns}
    assert by_name["cost"] == ColumnType.integer
    assert by_name["ward"] == ColumnType.string


def test_duckdb_rejects_non_select(tmp_path):
    wh = DuckDBWarehouse(str(tmp_path / "wh.duckdb"))
    with pytest.raises(ValueError):
        wh.query("DROP TABLE complaints")
