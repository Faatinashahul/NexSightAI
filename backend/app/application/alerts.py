"""Alert storage (mirrors GroupRepository) and the evaluation agent."""
from __future__ import annotations

import json
from dataclasses import dataclass

from app.domain.alert import Alert
from app.ports import FileStorage

_OPS = {">": lambda a, b: a > b, ">=": lambda a, b: a >= b,
        "<": lambda a, b: a < b, "<=": lambda a, b: a <= b,
        "==": lambda a, b: a == b}


class AlertRepository:
    def __init__(self, storage: FileStorage):
        self._fs = storage

    @staticmethod
    def _key(org_id: str, alert_id: str) -> str:
        return f"records/{org_id}/alerts/{alert_id}.json"

    @staticmethod
    def _index_key(org_id: str) -> str:
        return f"records/{org_id}/alerts/_index.json"

    def save(self, alert: Alert) -> None:
        self._fs.upload(self._key(alert.org_id, alert.id),
                        alert.model_dump_json(indent=2).encode(), "application/json")
        index = self._load_index(alert.org_id)
        index[alert.id] = {"dataset_id": alert.dataset_id, "name": alert.name}
        self._fs.upload(self._index_key(alert.org_id),
                        json.dumps(index, indent=2).encode(), "application/json")

    def get(self, org_id: str, alert_id: str) -> Alert | None:
        key = self._key(org_id, alert_id)
        if not self._fs.exists(key):
            return None
        return Alert.model_validate_json(self._fs.read(key))

    def list(self, org_id: str) -> list[Alert]:
        out = []
        for aid in self._load_index(org_id):
            a = self.get(org_id, aid)
            if a:
                out.append(a)
        return out

    def delete(self, org_id: str, alert_id: str) -> None:
        index = self._load_index(org_id)
        index.pop(alert_id, None)
        self._fs.upload(self._index_key(org_id),
                        json.dumps(index, indent=2).encode(), "application/json")

    def _load_index(self, org_id: str) -> dict:
        key = self._index_key(org_id)
        if not self._fs.exists(key):
            return {}
        return json.loads(self._fs.read(key))


@dataclass
class AlertStatus:
    alert: Alert
    value: float
    triggered: bool
    message: str


class AlertAgent:
    def __init__(self, warehouse, dataset_service, repo: AlertRepository):
        self._wh = warehouse
        self._ds = dataset_service
        self._repo = repo

    def evaluate(self, org_id: str, dataset_id: str | None = None,
                dashboard_id: str | None = None) -> list[AlertStatus]:
        out = []
        for alert in self._repo.list(org_id):
            if dataset_id and alert.dataset_id != dataset_id:
                continue
            if dashboard_id and alert.dashboard_id != dashboard_id:
                continue
            out.append(self._evaluate_one(org_id, alert))
        # triggered first, then by how far past threshold
        out.sort(key=lambda s: (not s.triggered, -abs(s.value)))
        return out

    def _evaluate_one(self, org_id: str, alert: Alert) -> AlertStatus:
        try:
            if alert.generated_sql:
                triggered = self._check_condition(alert.generated_sql)
                msg = (f"{alert.name}: {'⚠ condition met' if triggered else 'condition not met'} "
                       f"— {alert.description}")
                return AlertStatus(alert=alert, value=1.0 if triggered else 0.0,
                                   triggered=triggered, message=msg)
            value = self._measure(org_id, alert)
            triggered = _OPS[alert.op](value, alert.threshold)
            metric = f"{alert.agg}({alert.column or '*'})"
            msg = (f"{alert.name}: {metric} = {round(value, 2)} "
                   f"{'✓ over' if triggered else 'within'} threshold {alert.threshold}")
            return AlertStatus(alert=alert, value=round(value, 2), triggered=triggered, message=msg)
        except Exception as exc:      # noqa: BLE001
            return AlertStatus(alert=alert, value=0.0, triggered=False,
                               message=f"{alert.name}: couldn't evaluate ({exc})")

    def _check_condition(self, sql: str) -> bool:
        """Run a generated 'triggered' query and read its boolean result."""
        result = self._wh.query(sql)
        if not result.rows:
            return False
        row = result.rows[0]
        # prefer a column literally named "triggered"; else the first value
        for key, v in row.items():
            if key.lower() == "triggered":
                return bool(v) and v not in (0, "0", "false", "False")
        v = next(iter(row.values()), 0)
        return bool(v) and v not in (0, "0", "false", "False")

    def _measure(self, org_id: str, alert: Alert) -> float:
        # widget-attached alert: run the widget's own query, take its first numeric value
        if alert.metric_sql:
            result = self._wh.query(alert.metric_sql)
            for row in result.rows:
                for v in row.values():
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        return float(v)
            return 0.0
        resolved = self._ds.resolve(org_id, alert.dataset_id)
        if resolved is None or not resolved.tables:
            raise ValueError("dataset not found")
        # pick the first table that actually has the column (or any table for count)
        table = resolved.tables[0]
        if alert.column:
            for t in resolved.tables:
                cols = {c.name for s in self._wh.get_schema(t) for c in s.columns}
                if alert.column in cols:
                    table = t
                    break
        qt = self._wh.quote_identifier(table)
        expr = "COUNT(*)" if alert.agg == "count" and not alert.column \
            else f"{alert.agg.upper()}({self._wh.quote_identifier(alert.column)})"
        rows = self._wh.query(f"SELECT {expr} AS v FROM {qt}").rows
        return float(rows[0]["v"] or 0)
