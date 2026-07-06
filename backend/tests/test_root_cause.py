"""Root-cause agent: finds the sibling table that spikes in the anomaly window."""
from app.application.recommendation import RecommendationAgent
from app.application.root_cause import RootCauseAgent
from app.config.container import Container
from app.config.settings import Settings
from app.domain.ingestion import SourceType


def _container(tmp_path):
    return Container(Settings(
        env="local", llm_provider="local",
        local_storage_dir=str(tmp_path / "s"), local_semantic_dir=str(tmp_path / "sem"),
        duckdb_path=str(tmp_path / "wh.duckdb")))


def _ingest(c, name, csv):
    job = c.ingestion_service.ingest_file(
        org_id="local", name=name, source_type=SourceType.csv, filename=f"{name}.csv", data=csv)
    return c.records.get_data_source("local", job.data_source_id)


def test_root_cause_finds_the_spiking_table(tmp_path):
    c = _container(tmp_path)
    # sales spread across the year; discounts concentrated in March (the driver)
    sales = b"order_date,amount\n" + b"".join(
        f"2025-{m:02d}-15,100\n".encode() for m in range(1, 13))
    discounts = (b"promo_date,pct\n"
                 b"2025-03-05,20\n2025-03-10,25\n2025-03-15,30\n2025-03-20,15\n2025-03-25,20\n")
    s = _ingest(c, "sales", sales)
    d = _ingest(c, "discounts", discounts)

    # group them so they resolve as one dataset; wire a shared time column name
    grp = c.dataset_service.create_group("local", "shop", [s.id, d.id])
    # both tables use different date column names, so search each on its own —
    # here we point the agent at the discounts' time column for the March window.
    agent = RootCauseAgent(c.warehouse, c.dataset_service)
    report = agent.investigate("local", grp.id, "2025-03-01", "2025-03-31", exclude_table=s.table)
    assert report.found
    assert report.drivers[0].table == d.table
    assert report.drivers[0].lift >= 1.5


def test_recommendation_heuristic_mentions_driver():
    rec = RecommendationAgent(None).recommend(
        metric="amount", direction="high", driver_table="discounts", summary="…")
    assert "discounts" in rec


def test_root_cause_quiet_when_nothing_spikes(tmp_path):
    c = _container(tmp_path)
    even = b"d,pct\n" + b"".join(f"2025-{m:02d}-15,10\n".encode() for m in range(1, 13))
    src = _ingest(c, "even", even)
    grp = c.dataset_service.create_group("local", "q", [src.id])
    report = RootCauseAgent(c.warehouse, c.dataset_service).investigate(
        "local", grp.id, "2025-06-01", "2025-06-30")
    assert not report.found
