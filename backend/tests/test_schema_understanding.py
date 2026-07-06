"""Schema-understanding tests, fully offline via a fake LLMProvider.

Proves the agent profiles real tables, applies the model's interpretation, keeps
deterministic facts authoritative, discards anything hallucinated, and degrades
to heuristics when the model is unavailable.
"""
import json

from app.application.schema_service import SchemaUnderstandingService
from app.config.container import Container
from app.config.settings import Settings
from app.domain import LLMResult
from app.domain.ingestion import SourceType
from app.domain.semantics import ColumnRole
from app.ports import LLMProvider


class FakeLLM(LLMProvider):
    def __init__(self, text: str):
        self._text = text

    def generate(self, prompt, *, system=None, temperature=0.2,
                 max_tokens=2048, json_mode=False) -> LLMResult:
        return LLMResult(text=self._text, model="fake")


class BrokenLLM(LLMProvider):
    def generate(self, *a, **k) -> LLMResult:
        raise RuntimeError("no model available")


def _container(tmp_path) -> Container:
    return Container(Settings(
        env="local",
        local_storage_dir=str(tmp_path / "storage"),
        local_semantic_dir=str(tmp_path / "sem"),
        duckdb_path=str(tmp_path / "wh.duckdb"),
    ))


COMPLAINTS = (b"ward,repair_cost,reported_on\n"
              b"W1,100,2024-01-01\nW2,200,2024-02-01\nW1,50,2024-03-01\n")


def _ingest(c, name, data, filename):
    job = c.ingestion_service.ingest_file(
        org_id="local", name=name, source_type=SourceType.csv,
        filename=filename, data=data)
    return c.records.get_data_source("local", job.data_source_id)


def test_understand_merges_llm_interpretation_with_facts(tmp_path):
    c = _container(tmp_path)
    ds = _ingest(c, "Complaints", COMPLAINTS, "complaints.csv")

    payload = json.dumps({
        "domain": "public-works",
        "tables": [{
            "table": ds.table, "primary_key": ["ward"], "domain_hint": "complaints",
            "columns": [
                {"name": "ward", "role": "dimension", "business_term": "City zone"},
                {"name": "repair_cost", "role": "measure", "business_term": "Repair expenditure"},
                {"name": "reported_on", "role": "time", "business_term": "Report date"},
            ]}],
        "relationships": [],
    })
    svc = SchemaUnderstandingService(c.warehouse, FakeLLM(payload), c.semantic_store)
    k = svc.understand(ds.id, ds.table)

    assert k.domain == "public-works" and k.source == "llm"
    roles = {col.name: col.role for col in k.tables[0].columns}
    assert roles == {"ward": ColumnRole.dimension,
                     "repair_cost": ColumnRole.measure,
                     "reported_on": ColumnRole.time}
    assert k.business_terms["repair_cost"] == "Repair expenditure"
    # deterministic fact survived the LLM round-trip
    ward = next(col for col in k.tables[0].columns if col.name == "ward")
    assert ward.distinct_count == 2
    # persisted through the SemanticStore port
    assert c.semantic_store.get_semantic(ds.id)["domain"] == "public-works"


def test_hallucinated_columns_and_relationships_are_dropped(tmp_path):
    c = _container(tmp_path)
    ds = _ingest(c, "Complaints", COMPLAINTS, "complaints.csv")
    payload = json.dumps({
        "domain": "public-works",
        "tables": [{
            "table": ds.table, "primary_key": ["ward", "made_up_pk"],
            "columns": [
                {"name": "ward", "role": "dimension"},
                {"name": "ssn", "role": "identifier", "business_term": "Secret"},  # not real
            ]}],
        "relationships": [{"left": f"{ds.table}.ward", "right": "ghost.col"}],  # invalid
    })
    svc = SchemaUnderstandingService(c.warehouse, FakeLLM(payload), c.semantic_store)
    k = svc.understand(ds.id, ds.table)

    names = {col.name for col in k.tables[0].columns}
    assert "ssn" not in names and names == {"ward", "repair_cost", "reported_on"}
    assert k.tables[0].primary_key == ["ward"]          # made_up_pk dropped
    assert k.relationships == []                         # invalid join dropped


def test_relationship_between_two_tables_is_detected(tmp_path):
    c = _container(tmp_path)
    comp = _ingest(c, "Complaints",
                   b"complaint_id,ward,cost\n1,W1,100\n2,W2,200\n", "complaints.csv")
    logs = _ingest(c, "RepairLogs",
                   b"log_id,complaint_id,crew\n10,1,A\n11,2,B\n", "logs.csv")

    payload = json.dumps({
        "domain": "public-works",
        "tables": [
            {"table": comp.table, "primary_key": ["complaint_id"], "columns": []},
            {"table": logs.table, "primary_key": ["log_id"], "columns": []},
        ],
        "relationships": [
            {"left": f"{logs.table}.complaint_id", "right": f"{comp.table}.complaint_id",
             "kind": "many_to_one"},
            {"left": f"{logs.table}.complaint_id", "right": "nope.col"},  # dropped
        ],
    })
    svc = SchemaUnderstandingService(c.warehouse, FakeLLM(payload), c.semantic_store)
    k = svc.understand_tables("ds_join", [comp.table, logs.table])

    assert len(k.relationships) == 1
    assert k.relationships[0].right == f"{comp.table}.complaint_id"


def test_falls_back_to_heuristic_when_llm_unavailable(tmp_path):
    c = _container(tmp_path)
    ds = _ingest(c, "Complaints", COMPLAINTS, "complaints.csv")
    svc = SchemaUnderstandingService(c.warehouse, BrokenLLM(), c.semantic_store)
    k = svc.understand(ds.id, ds.table)

    assert k.source == "heuristic"
    roles = {col.name: col.role for col in k.tables[0].columns}
    assert roles["repair_cost"] == ColumnRole.measure
    assert roles["reported_on"] == ColumnRole.time
    assert roles["ward"] == ColumnRole.dimension


def test_understanding_requests_a_generous_token_budget(tmp_path):
    """Wide real-world tables need real room for a business term per column —
    confirm the LLM call now asks for a larger max_tokens than the default."""
    from app.application.schema_service import SchemaUnderstandingService

    calls = []
    class SpyLLM:
        def generate(self, prompt, *, system=None, temperature=0.2, max_tokens=2048, json_mode=False):
            calls.append(max_tokens)
            from app.domain import LLMResult
            return LLMResult(text="{}", model="fake")

    c = _container(tmp_path) if "_container" in dir() else None
    # build minimal deps directly to avoid depending on other test helpers
    from app.config.container import Container
    from app.config.settings import Settings
    cont = Container(Settings(env="local", llm_provider="local",
        local_storage_dir=str(tmp_path/"s"), local_semantic_dir=str(tmp_path/"m"),
        duckdb_path=str(tmp_path/"w.duckdb")))
    svc = SchemaUnderstandingService(cont.warehouse, SpyLLM(), cont.semantic_store)
    from app.domain.ingestion import SourceType
    job = cont.ingestion_service.ingest_file(org_id="local", name="t",
        source_type=SourceType.csv, filename="t.csv", data=b"a,b\n1,2\n")
    ds = cont.records.get_data_source("local", job.data_source_id)
    svc.understand_tables("ds1", [ds.table])
    assert calls and calls[0] >= 8192
