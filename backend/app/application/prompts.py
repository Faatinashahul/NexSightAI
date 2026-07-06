"""Prompt engineering for the schema understanding agent.

Only schema + bounded stats + a tiny sample are sent. The model is asked for a
strict JSON object; the service validates everything it returns against the
actual profiled columns, so hallucinated fields are discarded downstream.
"""
from __future__ import annotations

import json

from app.domain.profiling import TableProfile

SCHEMA_SYSTEM_PROMPT = """\
You are a data semantics expert. You are given one or more tables, each with its
columns, lightweight statistics, and a few sample rows. Infer the business
meaning of the data.

Classify every column into exactly one role:
- "measure": a numeric value meant to be aggregated (sum/avg), e.g. cost, amount, count
- "dimension": a categorical attribute used to group or filter, e.g. ward, category, status
- "time": a date or timestamp used as the time axis
- "identifier": a key or id (often high-cardinality, unique)

For each table also pick the most likely primary key (one or more columns).
For each column give a short human business_term (e.g. "ward" -> "City administrative zone").
If multiple tables share a key, list relationships as {"left":"table.col","right":"table.col","kind":"many_to_one"}.
Infer a single overall business domain (e.g. "public-works", "healthcare-operations", "retail-sales").

Respond with ONLY a JSON object, no prose, of this exact shape:
{
  "domain": "string",
  "tables": [
    {
      "table": "string",
      "primary_key": ["col"],
      "domain_hint": "string",
      "columns": [{"name": "col", "role": "measure|dimension|time|identifier", "business_term": "string"}]
    }
  ],
  "relationships": [{"left": "table.col", "right": "table.col", "kind": "many_to_one"}]
}
Use ONLY column names that appear in the input. Do not invent columns or tables.
"""


def build_user_payload(profiles: list[TableProfile]) -> str:
    payload = {
        "tables": [
            {
                "table": p.table,
                "row_count": p.row_count,
                "columns": [
                    {
                        "name": c.name,
                        "type": c.data_type,
                        "distinct_count": c.distinct_count,
                        "null_ratio": c.null_ratio,
                        "min": c.min,
                        "max": c.max,
                        "samples": c.samples,
                    }
                    for c in p.columns
                ],
                "sample_rows": p.sample_rows,
            }
            for p in profiles
        ]
    }
    return json.dumps(payload, default=str)
