"""Delete flows for sources, groups, and dashboards."""
from app.config.container import Container
from app.config.settings import Settings
from app.domain.ingestion import SourceType


def _c(tmp_path):
    return Container(Settings(env="local", llm_provider="local",
        local_storage_dir=str(tmp_path/"s"), local_semantic_dir=str(tmp_path/"m"),
        duckdb_path=str(tmp_path/"w.duckdb")))


def _src(c):
    job = c.ingestion_service.ingest_file(org_id="local", name="f", source_type=SourceType.csv,
        filename="f.csv", data=b"a,b\n1,2\n")
    return c.records.get_data_source("local", job.data_source_id)


def test_delete_source(tmp_path):
    c = _c(tmp_path); s = _src(c)
    assert any(d["id"] == s.id for d in c.dataset_service.list_datasets("local"))
    c.dataset_service.delete("local", s.id)
    assert not any(d["id"] == s.id for d in c.dataset_service.list_datasets("local"))


def test_delete_group(tmp_path):
    c = _c(tmp_path); s = _src(c)
    g = c.dataset_service.create_group("local", "grp", [s.id])
    c.dataset_service.delete("local", g.id)
    assert not any(d.get("id") == g.id for d in c.dataset_service.list_datasets("local"))


def test_delete_dashboard(tmp_path):
    c = _c(tmp_path); s = _src(c)
    g = c.dataset_service.create_group("local", "grp", [s.id])
    from app.domain.dashboard import Dashboard
    d = Dashboard(org_id="local", title="T", data_source_id=g.id, widgets=[])
    c.dashboard_repo.save(d)
    assert any(x["dashboard_id"] == d.dashboard_id for x in c.dashboard_repo.list("local"))
    c.dashboard_repo.delete("local", d.dashboard_id)
    assert not any(x["dashboard_id"] == d.dashboard_id for x in c.dashboard_repo.list("local"))
