"""Natural-language alert conditions: turned into a validated boolean query
once at creation, then evaluated with no LLM call."""
from app.application.alert_criteria import AlertCriteriaAgent, AlertCriteriaError
from app.application.alerts import AlertAgent
from app.config.container import Container
from app.config.settings import Settings
from app.domain import LLMResult
from app.domain.alert import Alert
from app.domain.ingestion import SourceType


def _c(tmp_path):
    return Container(Settings(env="local", llm_provider="local",
        local_storage_dir=str(tmp_path/"s"), local_semantic_dir=str(tmp_path/"m"),
        duckdb_path=str(tmp_path/"w.duckdb")))


class ScriptedLLM:
    """Returns a query that checks if row count exceeds 2 — simulating what a
    real model would produce for "alert me if there are more than 2 rows"."""
    def __init__(self, table):
        self._t = table

    def generate(self, prompt, *, system=None, temperature=0.0, json_mode=True, max_tokens=2048):
        import json as _json
        sql = f'SELECT CASE WHEN COUNT(*) > 2 THEN 1 ELSE 0 END AS triggered FROM "{self._t}"'
        return LLMResult(text=_json.dumps({"sql": sql, "description": "checks row count"}), model="fake")


def test_nl_condition_builds_and_evaluates(tmp_path):
    c = _c(tmp_path)
    job = c.ingestion_service.ingest_file(org_id="local", name="t", source_type=SourceType.csv,
        filename="t.csv", data=b"a\n1\n2\n3\n4\n")   # 4 rows -> condition (>2) should trigger
    ds = c.records.get_data_source("local", job.data_source_id)
    grp = c.dataset_service.create_group("local", "g", [ds.id])

    from app.application.sql_agent import SqlAgent
    scripted_sql_agent = SqlAgent(c.warehouse, ScriptedLLM(ds.table), c.semantic_store)
    c.schema_service.understand_tables(grp.id, [ds.table])  # populate semantics so generate() works
    criteria = AlertCriteriaAgent(scripted_sql_agent)

    sql = criteria.build(grp.id, "alert me if there are more than 2 rows")
    assert "triggered" in sql.lower()

    alert = Alert(org_id="local", dataset_id=grp.id, name="Row spike",
                 description="alert me if there are more than 2 rows", generated_sql=sql)
    c.alert_repo.save(alert)
    status = c.alert_agent.evaluate("local", grp.id)[0]
    assert status.triggered is True


def test_nl_condition_not_met(tmp_path):
    c = _c(tmp_path)
    job = c.ingestion_service.ingest_file(org_id="local", name="t", source_type=SourceType.csv,
        filename="t.csv", data=b"a\n1\n")   # 1 row -> condition (>2) should NOT trigger
    ds = c.records.get_data_source("local", job.data_source_id)
    grp = c.dataset_service.create_group("local", "g", [ds.id])
    sql = f'SELECT CASE WHEN COUNT(*) > 2 THEN 1 ELSE 0 END AS triggered FROM "{ds.table}"'
    alert = Alert(org_id="local", dataset_id=grp.id, name="Row spike",
                 description="x", generated_sql=sql)
    c.alert_repo.save(alert)
    status = c.alert_agent.evaluate("local", grp.id)[0]
    assert status.triggered is False


def test_criteria_error_is_clear_when_generation_fails(tmp_path):
    c = _c(tmp_path)

    class BrokenLLM:
        def generate(self, *a, **k):
            raise RuntimeError("model unavailable")

    from app.application.sql_agent import SqlAgent, SqlGenerationError
    job = c.ingestion_service.ingest_file(org_id="local", name="t", source_type=SourceType.csv,
        filename="t.csv", data=b"a\n1\n")
    ds = c.records.get_data_source("local", job.data_source_id)
    grp = c.dataset_service.create_group("local", "g", [ds.id])
    c.schema_service.understand_tables(grp.id, [ds.table])
    agent = AlertCriteriaAgent(SqlAgent(c.warehouse, BrokenLLM(), c.semantic_store, max_repairs=0))
    try:
        agent.build(grp.id, "something vague")
        assert False, "expected AlertCriteriaError"
    except AlertCriteriaError as exc:
        assert "Couldn't" in str(exc)


def test_dashboard_filter_on_evaluate(tmp_path):
    c = _c(tmp_path)
    job = c.ingestion_service.ingest_file(org_id="local", name="t", source_type=SourceType.csv,
        filename="t.csv", data=b"a\n1\n")
    ds = c.records.get_data_source("local", job.data_source_id)
    grp = c.dataset_service.create_group("local", "g", [ds.id])
    c.alert_repo.save(Alert(org_id="local", dataset_id=grp.id, name="dash-a",
                            dashboard_id="dashA", agg="count", op=">", threshold=0))
    c.alert_repo.save(Alert(org_id="local", dataset_id=grp.id, name="dash-b",
                            dashboard_id="dashB", agg="count", op=">", threshold=0))
    c.alert_repo.save(Alert(org_id="local", dataset_id=grp.id, name="dataset-wide",
                            agg="count", op=">", threshold=0))

    all_alerts = c.alert_agent.evaluate("local", grp.id)          # no dashboard filter
    assert len(all_alerts) == 3
    dash_a_only = c.alert_agent.evaluate("local", grp.id, dashboard_id="dashA")
    assert len(dash_a_only) == 1 and dash_a_only[0].alert.name == "dash-a"
