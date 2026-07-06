"""Alerts: create a rule, evaluate it, trigger on threshold."""
from app.application.alerts import AlertAgent, AlertRepository
from app.domain.alert import Alert
from app.config.container import Container
from app.config.settings import Settings
from app.domain.ingestion import SourceType


def _container(tmp_path):
    return Container(Settings(
        env="local", llm_provider="local",
        local_storage_dir=str(tmp_path / "s"), local_semantic_dir=str(tmp_path / "sem"),
        duckdb_path=str(tmp_path / "wh.duckdb")))


def _ingest(c):
    data = b"ward,cost\nW1,100\nW2,200\nW3,300\n"
    job = c.ingestion_service.ingest_file(
        org_id="local", name="v", source_type=SourceType.csv, filename="v.csv", data=data)
    return c.records.get_data_source("local", job.data_source_id)


def test_alert_triggers_over_threshold(tmp_path):
    c = _container(tmp_path)
    ds = _ingest(c)
    grp = c.dataset_service.create_group("local", "g", [ds.id])
    c.alert_repo.save(Alert(org_id="local", dataset_id=grp.id, name="High spend",
                            agg="sum", column="cost", op=">", threshold=500))
    statuses = c.alert_agent.evaluate("local", grp.id)
    assert len(statuses) == 1
    assert statuses[0].value == 600
    assert statuses[0].triggered is True


def test_alert_within_threshold_not_triggered(tmp_path):
    c = _container(tmp_path)
    ds = _ingest(c)
    grp = c.dataset_service.create_group("local", "g", [ds.id])
    c.alert_repo.save(Alert(org_id="local", dataset_id=grp.id, name="Row cap",
                            agg="count", op=">", threshold=100))
    s = c.alert_agent.evaluate("local", grp.id)[0]
    assert s.value == 3 and not s.triggered


def test_alert_list_and_delete(tmp_path):
    c = _container(tmp_path)
    ds = _ingest(c)
    grp = c.dataset_service.create_group("local", "g", [ds.id])
    a = Alert(org_id="local", dataset_id=grp.id, name="x", agg="count", op=">", threshold=1)
    c.alert_repo.save(a)
    assert len(c.alert_repo.list("local")) == 1
    c.alert_repo.delete("local", a.id)
    assert c.alert_repo.list("local") == []


def test_widget_attached_alert(tmp_path):
    c = _container(tmp_path)
    ds = _ingest(c)
    grp = c.dataset_service.create_group("local", "g", [ds.id])
    # an alert that watches a specific widget's query
    sql = f'SELECT SUM(cost) AS total FROM "{ds.table}"'
    c.alert_repo.save(Alert(org_id="local", dataset_id=grp.id, name="Widget spend",
                            metric_sql=sql, op=">", threshold=500, widget_title="Total cost"))
    s = c.alert_agent.evaluate("local", grp.id)[0]
    assert s.value == 600 and s.triggered
    assert s.alert.widget_title == "Total cost"
