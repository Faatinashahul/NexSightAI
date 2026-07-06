"""SQL-agent tests, fully offline via a scripted fake LLM.

Proves: correct results on the happy path, hallucinated columns rejected by the
dry-run, foreign tables blocked by the allowlist, and the repair loop fixing a
deliberately broken query.
"""
import json

import pytest

from app.application.schema_service import SchemaUnderstandingService
from app.application.sql_agent import SqlAgent, SqlGenerationError
from app.config.container import Container
from app.config.settings import Settings
from app.domain import LLMResult
from app.domain.ingestion import SourceType
from app.ports import LLMProvider


class ScriptedLLM(LLMProvider):
    """Returns canned responses in order; repeats the last one if exhausted."""
    def __init__(self, *responses: str):
        self._responses = list(responses)
        self.calls = 0

    def generate(self, prompt, *, system=None, temperature=0.2,
                 max_tokens=2048, json_mode=False) -> LLMResult:
        r = self._responses[min(self.calls, len(self._responses) - 1)]
        self.calls += 1
        return LLMResult(text=r, model="scripted")


class BrokenLLM(LLMProvider):
    def generate(self, *a, **k) -> LLMResult:
        raise RuntimeError("no model")


COMPLAINTS = (b"complaint_id,ward,repair_cost,reported_on\n"
              b"1,W1,100,2024-01-01\n2,W2,200,2024-02-01\n"
              b"3,W1,50,2024-03-01\n4,W7,400,2024-03-15\n")


def _setup(tmp_path):
    """Ingest a CSV and build heuristic semantics; return (container, table)."""
    c = Container(Settings(
        env="local", llm_provider="local",
        local_storage_dir=str(tmp_path / "s"), local_semantic_dir=str(tmp_path / "sem"),
        duckdb_path=str(tmp_path / "wh.duckdb")))
    job = c.ingestion_service.ingest_file(
        org_id="local", name="Complaints", source_type=SourceType.csv,
        filename="c.csv", data=COMPLAINTS)
    ds = c.records.get_data_source("local", job.data_source_id)
    # populate semantics deterministically (heuristic, no model needed)
    SchemaUnderstandingService(c.warehouse, BrokenLLM(), c.semantic_store)\
        .understand(ds.id, ds.table)
    return c, ds


def _sql(sql: str, desc="result") -> str:
    return json.dumps({"sql": sql, "description": desc, "params": {}})


def test_happy_path_generates_and_runs_correct_sql(tmp_path):
    c, ds = _setup(tmp_path)
    good = _sql(f'SELECT ward, SUM(repair_cost) AS total FROM "{ds.table}" '
               f'GROUP BY ward ORDER BY total DESC', "Total repair cost per ward")
    agent = SqlAgent(c.warehouse, ScriptedLLM(good), c.semantic_store)

    gq = agent.generate(ds.id, "total repair cost by ward")
    assert ds.table in gq.referenced_tables
    # the generated SQL actually returns the right numbers
    rows = c.warehouse.query(gq.sql).rows
    assert rows[0] == {"ward": "W7", "total": 400}
    assert {"ward": "W1", "total": 150} in rows


def test_hallucinated_column_is_rejected(tmp_path):
    c, ds = _setup(tmp_path)
    bad = _sql(f'SELECT made_up_col FROM "{ds.table}"')   # column does not exist
    agent = SqlAgent(c.warehouse, ScriptedLLM(bad), c.semantic_store, max_repairs=1)
    with pytest.raises(SqlGenerationError) as e:
        agent.generate(ds.id, "show me the made up column")
    assert "rejected" in str(e.value).lower() or "not found" in str(e.value).lower()


def test_foreign_table_is_blocked_by_allowlist(tmp_path):
    c, ds = _setup(tmp_path)
    sneaky = _sql('SELECT * FROM other_orgs_secrets')
    agent = SqlAgent(c.warehouse, ScriptedLLM(sneaky), c.semantic_store, max_repairs=0)
    with pytest.raises(SqlGenerationError) as e:
        agent.generate(ds.id, "dump everything")
    assert "not in this dataset" in str(e.value)


def test_repair_loop_fixes_a_broken_query(tmp_path):
    c, ds = _setup(tmp_path)
    broken = _sql(f'SELECT wardx, SUM(repair_cost) FROM "{ds.table}" GROUP BY wardx')
    fixed = _sql(f'SELECT ward, SUM(repair_cost) AS total FROM "{ds.table}" GROUP BY ward')
    llm = ScriptedLLM(broken, fixed)        # first wrong, then corrected
    agent = SqlAgent(c.warehouse, llm, c.semantic_store, max_repairs=2)

    gq = agent.generate(ds.id, "repair cost by ward")
    assert "ward" in gq.sql and "wardx" not in gq.sql
    assert llm.calls == 2                   # took exactly one repair
    assert c.warehouse.query(gq.sql).row_count == 3


def test_bigquery_alias_quoting_is_normalized(tmp_path):
    """A model that double-quotes an alias for BigQuery (a real syntax error
    there) gets auto-corrected to backticks before validation/execution."""
    from app.config.container import Container
    from app.config.settings import Settings
    from app.application.sql_agent import SqlAgent
    from app.domain import LLMResult

    class FakeWarehouse:
        dialect = "bigquery"
        def dry_run(self, sql):
            from app.domain.models import DryRunResult
            # Simulate BigQuery: a double-quoted alias is a real syntax error.
            if 'AS "' in sql:
                return DryRunResult(ok=False, error='Unexpected string literal')
            return DryRunResult(ok=True)
        def get_schema(self, table=None):
            return []

    class FakeStore:
        def get_semantic(self, dataset_id):
            return {"tables": [{"table": "t", "columns": [
                {"name": "Created Date", "role": "time", "data_type": "DATE"}]}]}

    class FakeLLM:
        def generate(self, prompt, *, system=None, temperature=0.0, json_mode=True, max_tokens=2048):
            sql = 'SELECT `Created Date` AS "Created Date", COUNT(*) AS "n" FROM t GROUP BY 1'
            return LLMResult(text='{"sql": "%s", "description": "d"}' % sql.replace('"', '\\"'),
                             model="fake")

    agent = SqlAgent(FakeWarehouse(), FakeLLM(), FakeStore())
    gq = agent.generate("ds1", "complaints over time")
    assert 'AS "' not in gq.sql          # bad alias quoting was normalized away
    assert "AS `Created Date`" in gq.sql or "`Created Date`" in gq.sql
