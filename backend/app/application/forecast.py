"""Forecast agent.

A transparent trend projection — least-squares linear fit over the series,
extended N periods forward — not a black-box model. Chosen deliberately: on the
small/short series DIOS handles, a simple trend is honest and defensible ("here
is the slope") rather than pretending to be a crystal ball. Deterministic, no
model call. Future date labels are extrapolated from the cadence of the series.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field


@dataclass
class ForecastPoint:
    label: str
    value: float
    projected: bool


@dataclass
class ForecastResult:
    value_column: str
    method: str = "linear trend"
    slope: float = 0.0
    points: list[ForecastPoint] = field(default_factory=list)   # history + projection
    summary: str = ""


def _fit(y: list[float]) -> tuple[float, float]:
    """Ordinary least squares slope/intercept over x = 0..n-1 (no numpy needed)."""
    n = len(y)
    xs = list(range(n))
    mx = sum(xs) / n
    my = sum(y) / n
    denom = sum((x - mx) ** 2 for x in xs) or 1e-9
    slope = sum((x - mx) * (v - my) for x, v in zip(xs, y)) / denom
    return slope, my - slope * mx


def _next_labels(labels: list[str], periods: int) -> list[str]:
    """Extend date-like labels (YYYY-MM-DD or YYYY-MM); else fall back to t+n."""
    last = labels[-1]
    m = re.fullmatch(r"(\d{4})-(\d{2})(?:-(\d{2}))?", last)
    out = []
    if m:
        y, mo = int(m.group(1)), int(m.group(2))
        day = m.group(3)
        for i in range(1, periods + 1):
            total = (y * 12 + (mo - 1)) + i
            ny, nmo = total // 12, total % 12 + 1
            out.append(f"{ny:04d}-{nmo:02d}" + (f"-{day}" if day else ""))
        return out
    return [f"t+{i}" for i in range(1, periods + 1)]


def forecast(rows: list[dict], value_column: str, label_column: str,
             periods: int = 3) -> ForecastResult:
    hist_labels, y = [], []
    for r in rows:
        v = r.get(value_column)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            y.append(float(v))
            hist_labels.append(str(r.get(label_column, len(y))))

    res = ForecastResult(value_column=value_column)
    if len(y) < 3:
        res.summary = "Not enough history to forecast."
        res.points = [ForecastPoint(l, round(v, 2), False) for l, v in zip(hist_labels, y)]
        return res

    slope, intercept = _fit(y)
    res.slope = round(slope, 3)
    res.points = [ForecastPoint(l, round(v, 2), False) for l, v in zip(hist_labels, y)]

    future_labels = _next_labels(hist_labels, periods)
    n = len(y)
    for i, lab in enumerate(future_labels):
        pred = intercept + slope * (n + i)
        res.points.append(ForecastPoint(lab, round(max(pred, 0.0), 2), True))

    direction = "rising" if slope > 0 else "falling" if slope < 0 else "flat"
    last_actual = y[-1]
    projected_end = res.points[-1].value
    pct = round((projected_end - last_actual) / last_actual * 100, 1) if last_actual else 0
    res.summary = (
        f"{value_column} is {direction} (~{abs(res.slope)} per period). "
        f"Projected {periods} period(s) out: {projected_end}"
        + (f", about {pct:+}% vs the latest {round(last_actual, 2)}." if last_actual else "."))
    return res
