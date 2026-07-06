"""Planner + dashboard-draft tests, fully offline.

Proves the planner grounds in real columns (dropping invented ones), falls back
to a sensible heuristic plan with no model, and that the draft service drives the
SQL agent per widget — isolating a widget whose SQL can't be generated.
"""
import json

from app.application.dashboard_service import DashboardDraftService
from app.application.planner import PlannerAgent
from app.application.schema_service import SchemaUnderstandingService
from app.application.sql_agent import SqlAgent
from app.config.container import Container
from app.config.settings import Settings
from app.domain import LLMResult
from app.domain.dashboard import ChartType
from app.domain.ingestion import SourceType
from app.ports import LLMProvider


class FakeLLM(LLMProvider):
    def __init__(self, text):
        self._text = text

    def generate(self, prompt, *, system=None, **k) -> LLMResult:
        return LLMResult(text=self._text, model="fake")


class ScriptedLLM(LLMProvider):
    def __init__(self, *responses):
        self._r = list(responses)
        self.calls = 0

    def generate(self, prompt, *, system=None, **k) -> LLMResult:
        r = self._r[min(self.calls, len(self._r) - 1)]
        self.calls += 1
        return LLMResult(text=r, model="scripted")


class BrokenLLM(LLMProvider):
    def generate(self, *a, **k):
        raise RuntimeError("no model")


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
        .understand(ds.id, ds.table)          # heuristic semantics (roles set)
    return c, ds


def test_planner_grounds_in_real_columns(tmp_path):
    c, ds = _setup(tmp_path)
    plan_json = json.dumps({
        "title": "Repair planning", "domain": "public-works", "objective": "plan repairs",
        "widgets": [
            {"title": "Total cost", "chart_type": "kpi", "question": "total repair cost",
             "measures": ["repair_cost"], "dimensions": []},
            {"title": "By ward", "chart_type": "bar", "question": "repair cost by ward",
             "measures": ["repair_cost", "ghost_measure"], "dimensions": ["ward"]},
        ]})
    plan = PlannerAgent(FakeLLM(plan_json), c.semantic_store).plan(ds.id, "repair planning")

    assert plan.source == "llm" and plan.title == "Repair planning"
    assert [w.chart_type for w in plan.widgets] == [ChartType.kpi, ChartType.bar]
    # the invented measure was dropped; the real ones kept
    assert plan.widgets[1].measures == ["repair_cost"]
    assert plan.widgets[1].dimensions == ["ward"]


def test_planner_heuristic_builds_sensible_dashboard(tmp_path):
    c, ds = _setup(tmp_path)
    plan = PlannerAgent(BrokenLLM(), c.semantic_store).plan(ds.id, "overview")

    assert plan.source == "heuristic" and len(plan.widgets) >= 2
    charts = {w.chart_type for w in plan.widgets}
    assert ChartType.kpi in charts          # a headline number for the measure
    assert ChartType.line in charts         # a trend, since there's a time column
    assert any(w.chart_type is ChartType.bar for w in plan.widgets)  # measure by dimension


def test_generate_drives_sql_agent_per_widget(tmp_path):
    c, ds = _setup(tmp_path)
    t = ds.table
    plan_json = json.dumps({
        "title": "Repairs", "domain": "public-works",
        "widgets": [
            {"title": "Total cost", "chart_type": "kpi", "question": "total repair cost",
             "measures": ["repair_cost"]},
            {"title": "By ward", "chart_type": "bar", "question": "repair cost by ward",
             "measures": ["repair_cost"], "dimensions": ["ward"]},
        ]})
    sql1 = json.dumps({"sql": f'SELECT SUM(repair_cost) AS total FROM "{t}"',
                       "description": "Total repair cost", "params": {}})
    sql2 = json.dumps({"sql": f'SELECT ward, SUM(repair_cost) AS total FROM "{t}" '
                              f'GROUP BY ward ORDER BY total DESC',
                       "description": "Repair cost by ward", "params": {}})

    planner = PlannerAgent(FakeLLM(plan_json), c.semantic_store)
    sql_agent = SqlAgent(c.warehouse, ScriptedLLM(sql1, sql2), c.semantic_store)
    draft = DashboardDraftService(planner, sql_agent, c.warehouse).generate(ds.id, "repairs")

    assert draft.title == "Repairs" and len(draft.widgets) == 2
    kpi, bar = draft.widgets
    assert kpi.error is None and kpi.rows[0]["total"] == 400 + 200 + 100 + 50
    assert bar.error is None and bar.rows[0] == {"ward": "W7", "total": 400}
    assert bar.encoding == {"x": "ward", "y": "total"}


def test_widget_failure_is_isolated(tmp_path):
    c, ds = _setup(tmp_path)
    t = ds.table
    plan_json = json.dumps({"title": "Mixed", "widgets": [
        {"title": "Good", "chart_type": "kpi", "question": "total repair cost"},
        {"title": "Bad", "chart_type": "bar", "question": "impossible"},
    ]})
    good = json.dumps({"sql": f'SELECT SUM(repair_cost) AS total FROM "{t}"',
                       "description": "ok", "params": {}})
    bad = json.dumps({"sql": f'SELECT nonexistent FROM "{t}"', "description": "x", "params": {}})

    planner = PlannerAgent(FakeLLM(plan_json), c.semantic_store)
    # widget 1 consumes `good`; widget 2 gets `bad` repeated through its repair attempts
    sql_agent = SqlAgent(c.warehouse, ScriptedLLM(good, bad), c.semantic_store, max_repairs=2)
    draft = DashboardDraftService(planner, sql_agent, c.warehouse).generate(ds.id, "mixed")

    assert draft.widgets[0].error is None and draft.widgets[0].rows is not None
    assert draft.widgets[1].error is not None and draft.widgets[1].sql is None
