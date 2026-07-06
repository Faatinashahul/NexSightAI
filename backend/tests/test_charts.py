"""Chart inference picks a useful chart for the request."""
from app.application.charts import infer_chart
from app.domain.dashboard import ChartType

CAT = [{"ward": "W1", "total": 100}, {"ward": "W2", "total": 200}]
TS = [{"month": "2024-01", "total": 100}, {"month": "2024-02", "total": 200}]


def test_time_question_picks_line():
    ct, _ = infer_chart(None, ["period", "total"], CAT, hint="repair cost over time")
    assert ct is ChartType.line


def test_time_column_picks_line_even_without_hint():
    ct, _ = infer_chart(None, ["month", "total"], TS)
    assert ct is ChartType.line


def test_share_question_picks_donut():
    ct, _ = infer_chart(None, ["ward", "total"], CAT, hint="what is the share of cost by ward")
    assert ct is ChartType.donut


def test_relationship_question_picks_scatter():
    rows = [{"cost": 1.0, "delay": 2.0}, {"cost": 3.0, "delay": 1.5}]
    ct, _ = infer_chart(None, ["cost", "delay"], rows, hint="relationship between cost and delay")
    assert ct is ChartType.scatter


def test_plain_comparison_picks_bar():
    ct, _ = infer_chart(None, ["ward", "total"], CAT, hint="compare cost by ward")
    assert ct is ChartType.bar


def test_explicit_request_is_respected():
    ct, enc = infer_chart(ChartType.pie, ["ward", "total"], CAT, hint="anything")
    assert ct is ChartType.pie and enc == {"x": "ward", "y": "total"}


def test_single_value_is_kpi():
    ct, _ = infer_chart(None, ["total"], [{"total": 750}])
    assert ct is ChartType.kpi
