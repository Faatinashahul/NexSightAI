"""Tests for multi-source data groups and the ask-anything assistant."""
import json

import pytest

from app.application.assistant import AssistantService
from app.application.dataset_service import DatasetError
from app.application.explainer import WidgetInsight
from app.application.schema_service import SchemaUnderstandingService
from app.application.sql_agent import SqlAgent
from app.config.container import Container
from app.config.settings import Settings
from app.domain import LLMResult
from app.domain.ingestion import SourceType
from app.ports import LLMProvider


class FakeLLM(LLMProvider):
    def __init__(self, text): self._text = text
    def generate(self, prompt, *, system=None, **k): return LLMResult(text=self._text, model="f")


class BrokenLLM(LLMProvider):
    def generate(self, *a, **k): raise RuntimeError("no model")


WARDS = (b"ward_id,ward_name,population\n"
         b"W1,North,1000\nW2,South,2000\nW7,East,500\n")
COMPLAINTS = (b"complaint_id,ward_id,repair_cost\n"
              b"1,W1,100\n2,W2,200\n3,W1,50\n4,W7,400\n")


def _container(tmp_path):
    return Container(Settings(
        env="local", llm_provider="local",
        local_storage_dir=str(tmp_path / "s"), local_semantic_dir=str(tmp_path / "sem"),
        duckdb_path=str(tmp_path / "wh.duckdb")))


def _ingest(c, name, data):
    job = c.ingestion_service.ingest_file(
        org_id="local", name=name, source_type=SourceType.csv,
        filename=f"{name}.csv", data=data)
    return c.records.get_data_source("local", job.data_source_id)


def test_group_creation_requires_at_least_one_source(tmp_path):
    c = _container(tmp_path)
    _ingest(c, "wards", WARDS)
    with pytest.raises(DatasetError):
        c.dataset_service.create_group("local", "Empty", [])


def test_group_resolves_all_member_tables(tmp_path):
    c = _container(tmp_path)
    wards = _ingest(c, "wards", WARDS)
    complaints = _ingest(c, "complaints", COMPLAINTS)
    group = c.dataset_service.create_group("local", "City ops", [wards.id, complaints.id])

    resolved = c.dataset_service.resolve("local", group.id)
    assert resolved.kind == "group" and len(resolved.tables) == 2
    assert {m["name"] for m in resolved.members} == {"wards", "complaints"}

    listed = c.dataset_service.list_datasets("local")
    kinds = {d["kind"] for d in listed}
    assert kinds == {"source", "group"}


def test_group_understanding_spans_tables(tmp_path):
    c = _container(tmp_path)
    wards = _ingest(c, "wards", WARDS)
    complaints = _ingest(c, "complaints", COMPLAINTS)
    group = c.dataset_service.create_group("local", "City ops", [wards.id, complaints.id])

    # heuristic understanding (no model) still produces multi-table semantics
    knowledge = SchemaUnderstandingService(c.warehouse, BrokenLLM(), c.semantic_store)\
        .understand_tables(group.id, resolved_tables(c, group.id))
    assert len(knowledge.tables) == 2
    assert c.dataset_service.get_semantics(group.id) is not None


def resolved_tables(c, dataset_id):
    return c.dataset_service.resolve("local", dataset_id).tables


def test_assistant_answers_with_data_and_chart(tmp_path):
    c = _container(tmp_path)
    ds = _ingest(c, "complaints", COMPLAINTS)
    SchemaUnderstandingService(c.warehouse, BrokenLLM(), c.semantic_store)\
        .understand(ds.id, ds.table)

    sql = json.dumps({"sql": f'SELECT ward_id, SUM(repair_cost) AS total FROM "{ds.table}" '
                             f'GROUP BY ward_id ORDER BY total DESC',
                      "description": "cost by ward", "params": {}})
    assistant = AssistantService(
        SqlAgent(c.warehouse, FakeLLM(sql), c.semantic_store),
        c.warehouse, WidgetInsight(BrokenLLM()))

    ans = assistant.ask(ds.id, "which ward has the highest repair cost")
    assert ans.rows[0] == {"ward_id": "W7", "total": 400}
    assert ans.chart is not None and ans.chart.chart_type.value == "bar"
    assert "W7" in ans.answer and "400" in ans.answer


def test_assistant_scalar_answer_has_no_chart(tmp_path):
    c = _container(tmp_path)
    ds = _ingest(c, "complaints", COMPLAINTS)
    SchemaUnderstandingService(c.warehouse, BrokenLLM(), c.semantic_store)\
        .understand(ds.id, ds.table)

    sql = json.dumps({"sql": f'SELECT SUM(repair_cost) AS total FROM "{ds.table}"',
                      "description": "total", "params": {}})
    assistant = AssistantService(
        SqlAgent(c.warehouse, FakeLLM(sql), c.semantic_store),
        c.warehouse, WidgetInsight(BrokenLLM()))

    ans = assistant.ask(ds.id, "what is the total repair cost")
    assert ans.rows == [{"total": 750}]
    assert ans.chart is None        # a single number reads as text, not a chart
