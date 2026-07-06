"""BigQuery loads set column_name_character_map=V2 for CSV (messy real-world
headers like 'X Coordinate (State Plane)' would otherwise reject the load)."""
import sys
import types


def _install_fake_bigquery():
    """Minimal fake of google.cloud.bigquery sufficient for BigQueryWarehouse."""
    class FakeLoadJobConfig:
        def __init__(self, source_format=None, write_disposition=None, autodetect=None):
            self.source_format = source_format
            self.write_disposition = write_disposition
            self.autodetect = autodetect
            self.column_name_character_map = None

    class FakeJob:
        def result(self):
            return self

    class FakeTable:
        num_rows = 3

    class FakeClient:
        def __init__(self, *a, **k):
            self.last_cfg = None
        def load_table_from_uri(self, uri, table_ref, job_config=None):
            self.last_cfg = job_config
            return FakeJob()
        def get_table(self, table_ref):
            return FakeTable()

    fake_bq = types.SimpleNamespace(
        Client=FakeClient, LoadJobConfig=FakeLoadJobConfig,
        SourceFormat=types.SimpleNamespace(CSV="CSV", PARQUET="PARQUET"),
        WriteDisposition=types.SimpleNamespace(WRITE_TRUNCATE="T", WRITE_APPEND="A"),
        DatasetReference=lambda project, dataset: (project, dataset),
        QueryJobConfig=lambda **k: types.SimpleNamespace(**k),
    )
    fake_google_cloud = types.ModuleType("google.cloud")
    fake_google_cloud.bigquery = fake_bq
    sys.modules["google.cloud"] = fake_google_cloud
    sys.modules["google.cloud.bigquery"] = fake_bq
    return FakeClient


def test_csv_load_sets_v2_character_map():
    _install_fake_bigquery()
    from app.adapters.warehouse.bigquery_warehouse import BigQueryWarehouse
    from app.domain.models import LoadRequest, SourceFormat

    wh = BigQueryWarehouse(project="p", dataset="d", location="US")
    result = wh.load_data(LoadRequest(table="t", source_uri="gs://b/f.csv", format=SourceFormat.csv))
    assert result.row_count == 3
    assert wh._client.last_cfg.column_name_character_map == "V2"


def test_parquet_load_does_not_set_character_map():
    _install_fake_bigquery()
    from app.adapters.warehouse.bigquery_warehouse import BigQueryWarehouse
    from app.domain.models import LoadRequest, SourceFormat

    wh = BigQueryWarehouse(project="p", dataset="d", location="US")
    wh.load_data(LoadRequest(table="t", source_uri="gs://b/f.parquet", format=SourceFormat.parquet))
    assert wh._client.last_cfg.column_name_character_map is None


def test_quote_identifier_allows_flexible_bigquery_names():
    _install_fake_bigquery()
    from app.adapters.warehouse.bigquery_warehouse import BigQueryWarehouse
    wh = BigQueryWarehouse(project="p", dataset="d", location="US")
    assert wh.quote_identifier("Unique Key") == "`Unique Key`"
    assert wh.quote_identifier("X Coordinate (State Plane)") == "`X Coordinate (State Plane)`"
    assert wh.quote_identifier("normal_col") == "`normal_col`"


def test_quote_identifier_rejects_actually_unsafe_names():
    _install_fake_bigquery()
    from app.adapters.warehouse.bigquery_warehouse import BigQueryWarehouse
    wh = BigQueryWarehouse(project="p", dataset="d", location="US")
    import pytest
    with pytest.raises(ValueError):
        wh.quote_identifier("bad`name")          # backtick would break out of quoting
    with pytest.raises(ValueError):
        wh.quote_identifier("")                  # empty
    with pytest.raises(ValueError):
        wh.quote_identifier("line\nbreak")        # control character


def test_container_wires_configurable_bytes_billed_cap():
    _install_fake_bigquery()
    from app.config.container import Container
    from app.config.settings import Settings
    s = Settings(env="gcp", llm_provider="gemini", gemini_api_key="x",
                 gcp_project="p", bq_dataset="d", bq_location="US",
                 bq_max_bytes_billed_gb=75)
    c = Container(s)
    wh = c.warehouse
    assert wh._max_bytes == 75 * 1024 ** 3
