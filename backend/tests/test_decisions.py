"""Tests for AI-assisted widgets, decision widgets, rename, and explanations."""
import json

from app.application.dashboard_editor import DashboardEditor
from app.application.decision_builder import DecisionBuilder
from app.application.explainer import WidgetInsight, widget_rationale
from app.application.schema_service import SchemaUnderstandingService
from app.application.sql_agent import SqlAgent
from app.application.widget_builder import WidgetBuilder
from app.config.container import Container
from app.config.settings import Settings
from app.domain import LLMResult
from app.domain.catalog import WidgetRequest
from app.domain.dashboard import ChartType
from app.domain.ingestion import SourceType
from app.ports import LLMProvider


class FakeLLM(LLMProvider):
    def __init__(self, text): self._text = text
    def generate(self, prompt, *, system=None, **k): return LLMResult(text=self._text, model="f")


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


def _editor_with_sql(c, *sqls):
    sql_llm = FakeLLM(sqls[0]) if len(sqls) == 1 else _Scripted(*sqls)
    return DashboardEditor(
        c.dashboard_repo, WidgetBuilder(c.warehouse), c.dataset_service,
        SqlAgent(c.warehouse, sql_llm, c.semantic_store), c.warehouse,
        DecisionBuilder(BrokenLLM()))


class _Scripted(LLMProvider):
    def __init__(self, *r): self._r = list(r); self.n = 0
    def generate(self, *a, **k):
        out = self._r[min(self.n, len(self._r) - 1)]; self.n += 1
        return LLMResult(text=out, model="s")


def test_rationale_is_set_on_custom_widgets(tmp_path):
    c, ds = _setup(tmp_path)
    dash = c.dashboard_editor.create_blank("local", ds.id, "Board")
    c.dashboard_editor.add_widget("local", dash.dashboard_id, WidgetRequest(
        chart_type=ChartType.bar, measures=["repair_cost"], dimensions=["ward"]))
    w = c.runtime_renderer.open("local", dash.dashboard_id).widgets[0]
    assert w.rationale and "ward" in w.rationale         # "why this widget"


def test_ai_widget_infers_chart_from_result(tmp_path):
    c, ds = _setup(tmp_path)
    t = ds.table
    sql = json.dumps({"sql": f'SELECT ward, SUM(repair_cost) AS total FROM "{t}" '
                             f'GROUP BY ward ORDER BY total DESC',
                      "description": "Repair cost by ward", "params": {}})
    editor = _editor_with_sql(c, sql)
    dash = editor.create_blank("local", ds.id, "AI board")
    editor.add_ai_widget("local", dash.dashboard_id, "compare cost across wards")

    w = c.runtime_renderer.open("local", dash.dashboard_id).widgets[0]
    assert w.chart_type is ChartType.bar               # 2 cols, non-time -> bar
    assert w.encoding == {"x": "ward", "y": "total"}
    assert w.rows[0] == {"ward": "W7", "total": 400}
    assert w.rationale


def test_decision_widget_produces_recommendation(tmp_path):
    c, ds = _setup(tmp_path)
    t = ds.table
    sql = json.dumps({"sql": f'SELECT ward, SUM(repair_cost) AS total FROM "{t}" '
                             f'GROUP BY ward ORDER BY total DESC',
                      "description": "by ward", "params": {}})
    editor = _editor_with_sql(c, sql)              # DecisionBuilder uses BrokenLLM -> heuristic
    dash = editor.create_blank("local", ds.id, "Decision board")
    editor.add_decision_widget("local", dash.dashboard_id, "which ward needs repair budget most")

    w = c.runtime_renderer.open("local", dash.dashboard_id).widgets[0]
    assert w.chart_type is ChartType.decision
    assert w.note and "W7" in w.note                   # heuristic picks the leader
    assert w.grid.w == 12


def test_rename_workspace(tmp_path):
    c, ds = _setup(tmp_path)
    dash = c.dashboard_editor.create_blank("local", ds.id, "Old name")
    c.dashboard_editor.rename("local", dash.dashboard_id, "New name")
    assert c.runtime_renderer.open("local", dash.dashboard_id).title == "New name"


def test_insight_describes_data_with_heuristic():
    insight = WidgetInsight(BrokenLLM())
    text = insight.describe("Cost by ward", ["ward", "total"],
                            [{"ward": "W7", "total": 400}, {"ward": "W2", "total": 200}])
    assert "W7" in text and "400" in text

    rationale = widget_rationale("Cost by ward", ChartType.bar, {"x": "ward", "y": "total"})
    assert "ward" in rationale
