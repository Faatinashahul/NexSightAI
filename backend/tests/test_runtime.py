"""Dashboard assembly + runtime tests, fully offline.

Proves: deterministic grid layout, create -> persist -> open roundtrip with
correct data, that opening a saved dashboard uses NO AI (the renderer has no LLM
dependency at all), and that widgets which failed SQL generation are not saved.
"""
import json

import pytest

from app.application.dashboard_creator import DashboardCreator, DashboardError
from app.application.dashboard_repository import DashboardRepository
from app.application.dashboard_service import DashboardDraftService
from app.application.layout import assign_layout
from app.application.planner import PlannerAgent
from app.application.runtime_renderer import DashboardNotFound, RuntimeRenderer
from app.application.schema_service import SchemaUnderstandingService
from app.application.sql_agent import SqlAgent
from app.config.container import Container
from app.config.settings import Settings
from app.domain import LLMResult
from app.domain.dashboard import ChartType, DraftWidget
from app.domain.ingestion import SourceType
from app.ports import LLMProvider


class FakeLLM(LLMProvider):
    def __init__(self, text): self._text = text
    def generate(self, prompt, *, system=None, **k): return LLMResult(text=self._text, model="f")


class ScriptedLLM(LLMProvider):
    def __init__(self, *r): self._r = list(r); self.calls = 0
    def generate(self, prompt, *, system=None, **k):
        out = self._r[min(self.calls, len(self._r) - 1)]; self.calls += 1
        return LLMResult(text=out, model="s")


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


def _creator(c, plan_json, *sqls):
    drafts = DashboardDraftService(
        PlannerAgent(FakeLLM(plan_json), c.semantic_store),
        SqlAgent(c.warehouse, ScriptedLLM(*sqls), c.semantic_store),
        c.warehouse)
    return DashboardCreator(drafts, DashboardRepository(c.file_storage))


def _plan(t):
    return json.dumps({"title": "Repairs", "domain": "public-works", "widgets": [
        {"title": "Total cost", "chart_type": "kpi", "question": "total repair cost",
         "measures": ["repair_cost"]},
        {"title": "By ward", "chart_type": "bar", "question": "repair cost by ward",
         "measures": ["repair_cost"], "dimensions": ["ward"]},
    ]})


def _sqls(t):
    return (json.dumps({"sql": f'SELECT SUM(repair_cost) AS total FROM "{t}"',
                        "description": "total", "params": {}}),
            json.dumps({"sql": f'SELECT ward, SUM(repair_cost) AS total FROM "{t}" '
                               f'GROUP BY ward ORDER BY total DESC',
                        "description": "by ward", "params": {}}))


def test_layout_packs_kpis_and_charts_without_overlap():
    widgets = [
        DraftWidget(title="k1", chart_type=ChartType.kpi, question="q", sql="SELECT 1"),
        DraftWidget(title="k2", chart_type=ChartType.kpi, question="q", sql="SELECT 1"),
        DraftWidget(title="bar", chart_type=ChartType.bar, question="q", sql="SELECT 1"),
        DraftWidget(title="line", chart_type=ChartType.line, question="q", sql="SELECT 1"),
    ]
    specs = assign_layout(widgets)
    g = {s.title: s.grid for s in specs}
    assert (g["k1"].x, g["k1"].y, g["k1"].w) == (0, 0, 3)
    assert (g["k2"].x, g["k2"].y, g["k2"].w) == (3, 0, 3)
    assert (g["bar"].x, g["bar"].y, g["bar"].w) == (0, 2, 6)   # charts start below KPI row
    assert (g["line"].x, g["line"].y, g["line"].w) == (6, 2, 6)


def test_create_persists_dashboard_with_layout(tmp_path):
    c, ds = _setup(tmp_path)
    dash = _creator(c, _plan(ds.table), *_sqls(ds.table)).create("local", ds.id, "repairs")

    assert dash.title == "Repairs" and len(dash.widgets) == 2
    kpi = next(w for w in dash.widgets if w.chart_type is ChartType.kpi)
    bar = next(w for w in dash.widgets if w.chart_type is ChartType.bar)
    assert kpi.grid.w == 3 and bar.grid.w == 6 and bar.grid.y == 2
    assert kpi.sql and bar.sql        # validated SQL persisted on each widget
    # round-trips from storage
    reloaded = DashboardRepository(c.file_storage).get("local", dash.dashboard_id)
    assert reloaded.dashboard_id == dash.dashboard_id


def test_open_replays_saved_sql_with_no_ai(tmp_path):
    c, ds = _setup(tmp_path)
    dash = _creator(c, _plan(ds.table), *_sqls(ds.table)).create("local", ds.id, "repairs")

    # renderer is constructed with ONLY a warehouse + repo — no LLM anywhere
    renderer = RuntimeRenderer(c.warehouse, DashboardRepository(c.file_storage))
    rendered = renderer.open("local", dash.dashboard_id)

    assert rendered.title == "Repairs" and len(rendered.widgets) == 2
    by_type = {w.chart_type: w for w in rendered.widgets}
    assert by_type[ChartType.kpi].rows[0]["total"] == 400 + 200 + 100 + 50
    assert by_type[ChartType.bar].rows[0] == {"ward": "W7", "total": 400}
    # grid + encoding survive into the runtime payload
    assert by_type[ChartType.bar].grid.w == 6


def test_open_missing_dashboard_raises(tmp_path):
    c, _ = _setup(tmp_path)
    renderer = RuntimeRenderer(c.warehouse, DashboardRepository(c.file_storage))
    with pytest.raises(DashboardNotFound):
        renderer.open("local", "dash_nope")


def test_failed_widgets_are_not_saved(tmp_path):
    c, ds = _setup(tmp_path)
    t = ds.table
    good = json.dumps({"sql": f'SELECT SUM(repair_cost) AS total FROM "{t}"',
                       "description": "ok", "params": {}})
    bad = json.dumps({"sql": f'SELECT nonexistent FROM "{t}"', "description": "x", "params": {}})
    dash = _creator(c, _plan(t), good, bad, bad, bad).create("local", ds.id, "repairs")
    assert len(dash.widgets) == 1                       # the broken widget was dropped
    assert dash.widgets[0].chart_type is ChartType.kpi


def test_list_dashboards(tmp_path):
    c, ds = _setup(tmp_path)
    creator = _creator(c, _plan(ds.table), *_sqls(ds.table))
    dash = creator.create("local", ds.id, "repairs")
    listing = RuntimeRenderer(c.warehouse, DashboardRepository(c.file_storage)).list("local")
    assert any(d["dashboard_id"] == dash.dashboard_id for d in listing)
