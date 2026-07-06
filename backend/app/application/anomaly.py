"""Anomaly-detection agent.

Deterministic and dependency-light: flags unusual points in a numeric series
using a robust z-score (median + MAD), which resists being skewed by the very
outliers it's trying to find. No model call — so it always works — and the
summary is written by heuristic; an LLM can narrate it later if desired.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Anomaly:
    label: str
    value: float
    score: float          # robust z-score
    direction: str        # "high" | "low"


@dataclass
class AnomalyReport:
    value_column: str
    anomalies: list[Anomaly] = field(default_factory=list)
    summary: str = ""
    baseline: float = 0.0     # the typical (median) value

    @property
    def found(self) -> bool:
        return bool(self.anomalies)


def _median(xs: list[float]) -> float:
    s = sorted(xs)
    n = len(s)
    if n == 0:
        return 0.0
    mid = n // 2
    return s[mid] if n % 2 else (s[mid - 1] + s[mid]) / 2


def find_anomalies(rows: list[dict], value_column: str, label_column: str | None = None,
                   threshold: float = 3.5) -> AnomalyReport:
    values, labels = [], []
    for i, r in enumerate(rows):
        v = r.get(value_column)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            values.append(float(v))
            labels.append(str(r.get(label_column, i)) if label_column else str(i))

    report = AnomalyReport(value_column=value_column)
    if len(values) < 4:
        report.summary = "Not enough points to judge what's unusual."
        return report

    med = _median(values)
    mad = _median([abs(v - med) for v in values]) or 1e-9
    report.baseline = round(med, 2)

    for label, v in zip(labels, values):
        score = 0.6745 * (v - med) / mad         # robust z-score
        if abs(score) >= threshold:
            report.anomalies.append(Anomaly(
                label=label, value=round(v, 2), score=round(score, 2),
                direction="high" if v > med else "low"))

    report.anomalies.sort(key=lambda a: abs(a.score), reverse=True)
    if report.anomalies:
        top = report.anomalies[0]
        mult = round(top.value / med, 1) if med else 0
        report.summary = (
            f"{len(report.anomalies)} unusual point"
            f"{'s' if len(report.anomalies) > 1 else ''} in {value_column}. "
            f"The biggest is {top.label} at {top.value} — "
            f"{'well above' if top.direction == 'high' else 'well below'} the "
            f"typical {report.baseline}"
            + (f" (~{mult}×)" if mult and top.direction == 'high' else "") + ".")
    else:
        report.summary = f"No unusual points — {value_column} stays near {report.baseline}."
    return report
