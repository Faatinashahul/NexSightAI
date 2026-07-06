"""Move/resize: a widget's grid position persists across reopen."""
from app.config.container import Container
from app.config.settings import Settings
from app.domain.ingestion import SourceType


def _c(tmp_path):
    return Container(Settings(env="local", llm_provider="local",
        local_storage_dir=str(tmp_path/"s"), local_semantic_dir=str(tmp_path/"m"),
        duckdb_path=str(tmp_path/"w.duckdb")))


def test_update_layout_persists_position(tmp_path):
    c = _c(tmp_path)
    job = c.ingestion_service.ingest_file(org_id="local", name="t", source_type=SourceType.csv,
        filename="t.csv", data=b"a,b\n1,2\n2,3\n")
    ds = c.records.get_data_source("local", job.data_source_id)
    grp = c.dataset_service.create_group("local", "g", [ds.id])
    dash = c.dashboard_editor.create_blank("local", grp.id, "W")
    dash = c.dashboard_editor.add_widget(
        "local", dash.dashboard_id,
        __import__("app.domain.catalog", fromlist=["WidgetRequest"]).WidgetRequest(
            chart_type="kpi", measures=["b"]))
    wid = dash.widgets[0].id

    c.dashboard_editor.update_layout("local", dash.dashboard_id,
        [{"id": wid, "x": 3, "y": 6, "w": 4, "h": 5}])

    reopened = c.dashboard_repo.get("local", dash.dashboard_id)
    g = next(w.grid for w in reopened.widgets if w.id == wid)
    assert (g.x, g.y, g.w, g.h) == (3, 6, 4, 5)


def test_update_layout_ignores_unknown_widget_ids(tmp_path):
    c = _c(tmp_path)
    job = c.ingestion_service.ingest_file(org_id="local", name="t", source_type=SourceType.csv,
        filename="t.csv", data=b"a,b\n1,2\n")
    ds = c.records.get_data_source("local", job.data_source_id)
    grp = c.dataset_service.create_group("local", "g", [ds.id])
    dash = c.dashboard_editor.create_blank("local", grp.id, "W")
    # no error even if positions reference a widget that doesn't exist
    c.dashboard_editor.update_layout("local", dash.dashboard_id,
        [{"id": "nope", "x": 0, "y": 0, "w": 1, "h": 1}])
