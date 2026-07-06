"""Global date filter: the same widget/question re-scopes to a date range."""
from app.application.date_filter import DateRange, apply_date_filter
from app.config.container import Container
from app.config.settings import Settings
from app.domain.ingestion import SourceType


class TimeSqlAgent:
    """Stand-in SQL agent that returns a fixed time-series query."""
    def __init__(self, table):
        self._t = table

    def generate(self, dataset_id, question):
        from app.domain.query import GeneratedQuery
        return GeneratedQuery(sql=f'SELECT visit_date, COUNT(*) AS n FROM "{self._t}" GROUP BY visit_date',
                              description="", referenced_tables=[self._t])


def _container(tmp_path):
    return Container(Settings(
        env="local", llm_provider="local",
        local_storage_dir=str(tmp_path / "s"), local_semantic_dir=str(tmp_path / "sem"),
        duckdb_path=str(tmp_path / "wh.duckdb")))


def test_date_filter_scopes_the_same_query(tmp_path):
    c = _container(tmp_path)
    data = (b"visit_date,doctor\n"
            b"2025-03-01,A\n2025-06-01,B\n2026-03-01,A\n2026-09-01,C\n")
    job = c.ingestion_service.ingest_file(
        org_id="local", name="v", source_type=SourceType.csv, filename="v.csv", data=data)
    ds = c.records.get_data_source("local", job.data_source_id)

    base = f'SELECT visit_date, COUNT(*) AS n FROM "{ds.table}" GROUP BY visit_date'
    # full range
    assert len(c.warehouse.query(base).rows) == 4
    # 2025 only
    q25 = apply_date_filter(base, "visit_date", DateRange("2025-01-01", "2025-12-31"), c.warehouse.dialect)
    assert len(c.warehouse.query(q25).rows) == 2
    # 2026 only — same base query, different window
    q26 = apply_date_filter(base, "visit_date", DateRange("2026-01-01", "2026-12-31"), c.warehouse.dialect)
    assert len(c.warehouse.query(q26).rows) == 2


def test_assistant_applies_date_range(tmp_path):
    c = _container(tmp_path)
    data = b"visit_date,doctor\n2025-03-01,A\n2026-03-01,A\n2026-09-01,C\n"
    job = c.ingestion_service.ingest_file(
        org_id="local", name="v", source_type=SourceType.csv, filename="v.csv", data=data)
    ds = c.records.get_data_source("local", job.data_source_id)

    from app.application.assistant import AssistantService
    from app.application.explainer import WidgetInsight

    class Broken:
        def generate(self, *a, **k): raise RuntimeError("x")

    svc = AssistantService(TimeSqlAgent(ds.table), c.warehouse, WidgetInsight(Broken()))
    all_ans = svc.ask("d", "visits over time")
    assert len(all_ans.rows) == 3
    scoped = svc.ask("d", "visits over time",
                     date_range=DateRange("2026-01-01", "2026-12-31"), time_column="visit_date")
    assert len(scoped.rows) == 2
    assert "2026" in scoped.sql and "2025" not in scoped.sql


def test_filter_skipped_when_column_absent(tmp_path):
    """A widget whose table lacks the time column must not error under a range."""
    from app.application.date_filter import DateRange, run_with_date_filter
    c = _container(tmp_path)
    data = b"doctor_id,name\nD1,A\nD2,B\n"          # no date column
    job = c.ingestion_service.ingest_file(
        org_id="local", name="docs", source_type=SourceType.csv, filename="d.csv", data=data)
    ds = c.records.get_data_source("local", job.data_source_id)
    sql = f'SELECT doctor_id, COUNT(*) AS n FROM "{ds.table}" GROUP BY doctor_id'
    # would raise a binder error if the filter were applied blindly
    res = run_with_date_filter(c.warehouse, sql, "visit_date",
                               DateRange("2026-06-05", "2026-07-05"))
    assert len(res.rows) == 2
