"""Anomaly detection and forecasting agents."""
from app.application.anomaly import find_anomalies
from app.application.forecast import forecast


def test_anomaly_flags_the_spike():
    rows = [{"m": "2025-01", "n": 100}, {"m": "2025-02", "n": 105},
            {"m": "2025-03", "n": 700}, {"m": "2025-04", "n": 98},
            {"m": "2025-05", "n": 102}, {"m": "2025-06", "n": 101}]
    rep = find_anomalies(rows, "n", "m")
    assert rep.found
    assert rep.anomalies[0].label == "2025-03"
    assert rep.anomalies[0].direction == "high"
    assert "2025-03" in rep.summary


def test_anomaly_quiet_series_has_none():
    rows = [{"m": i, "n": 100 + (i % 3)} for i in range(12)]
    rep = find_anomalies(rows, "n", "m")
    assert not rep.found


def test_forecast_extends_upward_trend():
    rows = [{"m": "2026-01", "n": 100}, {"m": "2026-02", "n": 120},
            {"m": "2026-03", "n": 140}]
    res = forecast(rows, "n", "m", periods=2)
    assert res.slope > 0
    projected = [p for p in res.points if p.projected]
    assert len(projected) == 2
    assert projected[0].label == "2026-04"          # date cadence continued
    assert projected[-1].value > 140                # trend extended up


def test_forecast_needs_history():
    res = forecast([{"m": "1", "n": 5}], "n", "m")
    assert "Not enough" in res.summary
