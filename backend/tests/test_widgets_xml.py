"""Tests for the manual widget builder, XML persistence, and dashboard editing."""
from app.application.dashboard_editor import DashboardEditor
from app.application.dashboard_repository import DashboardRepository
from app.application.dashboard_xml import from_xml, to_xml
from app.application.schema_service import SchemaUnderstandingService
from app.application.widget_builder import WidgetBuilder, WidgetBuildError
from app.config.container import Container
from app.config.settings import Settings
from app.domain.catalog import WidgetRequest
from app.domain.dashboard import (
    ChartType, Dashboard, GridPos, WidgetSpec,
)
from app.domain.ingestion import SourceType
from app.ports import LLMProvider


class BrokenLLM(LLMProvider):
    def generate(self, *a, **k): raise RuntimeError("no model")


COMPLAINTS = (b"complaint_id,ward,repair_cost,reported_on\n"
              b"1,W1,100,2024-01-01\n2,W2,200,2024-02-01\n"
              b"3,W1,50,2024-03-01\n4,W7,400,2024-03-15\n")


def _setup(tmp_path):
    c = Container(Settings(
        env="local", llm_provider="local",
        local_storage_dir=str(tmp_path / "s"), local_semantic_dir=str(tmp_path / "sem"),
        duckdb_path=str(tmp_path / "wh.duckdb")))
    job = c.ingestion_service.ingest_file(
        org_id="local", name="Complaints", source_type=SourceType.csv,
        filename="c.csv", data=COMPLAINTS)
    ds = c.records.get_data_source("local", job.data_source_id)
    SchemaUnderstandingService(c.warehouse, BrokenLLM(), c.semantic_store)\
        .understand(ds.id, ds.table)
    return c, ds


# --- XML persistence ---

def test_dashboard_xml_roundtrip():
    dash = Dashboard(
        org_id="local", data_source_id="ds_1", title="Repairs & Costs", domain="public-works",
        widgets=[
            WidgetSpec(id="w1", title="Total", chart_type=ChartType.kpi,
                       sql="SELECT SUM(cost) AS cost FROM t WHERE cost > 0",  # has < / >
                       encoding={"value": "cost"}, grid=GridPos(x=0, y=0, w=3, h=2)),
            WidgetSpec(id="w2", title="By ward", chart_type=ChartType.bar,
                       sql='SELECT ward, SUM(cost) AS cost FROM t GROUP BY ward',
                       encoding={"x": "ward", "y": "cost"}, grid=GridPos(x=0, y=2, w=6, h=4)),
        ])
    restored = from_xml(to_xml(dash))

    assert restored.dashboard_id == dash.dashboard_id
    assert restored.title == "Repairs & Costs" and restored.domain == "public-works"
    assert len(restored.widgets) == 2
    w1, w2 = restored.widgets
    assert w1.chart_type is ChartType.kpi and w1.encoding == {"value": "cost"}
    assert "cost > 0" in w1.sql                       # special chars survived
    assert w2.grid.w == 6 and w2.encoding == {"x": "ward", "y": "cost"}


# --- widget builder ---

def test_builder_makes_valid_bar_and_kpi(tmp_path):
    c, ds = _setup(tmp_path)
    builder = WidgetBuilder(c.warehouse)

    bar = builder.build(ds.table, WidgetRequest(
        chart_type=ChartType.bar, measures=["repair_cost"], dimensions=["ward"]))
    assert bar.encoding == {"x": "ward", "y": "repair_cost"}
    rows = c.warehouse.query(bar.sql).rows
    assert rows[0] == {"ward": "W7", "repair_cost": 400}

    kpi = builder.build(ds.table, WidgetRequest(chart_type=ChartType.kpi, measures=["repair_cost"]))
    assert c.warehouse.query(kpi.sql).rows[0]["repair_cost"] == 750


def test_builder_line_uses_time_column(tmp_path):
    c, ds = _setup(tmp_path)
    spec = WidgetBuilder(c.warehouse).build(ds.table, WidgetRequest(
        chart_type=ChartType.line, measures=["repair_cost"],
        time_column="reported_on", time_grain="month"))
    assert spec.encoding == {"x": "period", "y": "repair_cost"}
    assert c.warehouse.query(spec.sql).columns == ["period", "repair_cost"]


def test_builder_rejects_bad_field_counts(tmp_path):
    c, ds = _setup(tmp_path)
    import pytest
    with pytest.raises(WidgetBuildError):
        # bar requires a dimension
        WidgetBuilder(c.warehouse).build(ds.table, WidgetRequest(
            chart_type=ChartType.bar, measures=["repair_cost"], dimensions=[]))


# --- editor: blank + add + remove, persisted as XML ---

def test_editor_blank_add_remove_roundtrip(tmp_path):
    c, ds = _setup(tmp_path)
    editor = c.dashboard_editor

    dash = editor.create_blank("local", ds.id, "Manual board")
    assert dash.widgets == []

    editor.add_widget("local", dash.dashboard_id, WidgetRequest(
        chart_type=ChartType.kpi, measures=["repair_cost"]))
    editor.add_widget("local", dash.dashboard_id, WidgetRequest(
        chart_type=ChartType.bar, measures=["repair_cost"], dimensions=["ward"]))

    # reloaded from XML on disk, then rendered with no AI
    rendered = c.runtime_renderer.open("local", dash.dashboard_id)
    assert len(rendered.widgets) == 2
    kpi = next(w for w in rendered.widgets if w.chart_type is ChartType.kpi)
    assert kpi.rows[0]["repair_cost"] == 750
    bar = next(w for w in rendered.widgets if w.chart_type is ChartType.bar)
    assert bar.grid.y == 2                            # placed below the KPI row

    editor.remove_widget("local", dash.dashboard_id, kpi.id)
    assert len(c.runtime_renderer.open("local", dash.dashboard_id).widgets) == 1
