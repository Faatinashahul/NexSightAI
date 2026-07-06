"""Prompt engineering for the SQL agent.

The model is grounded in the real schema (tables, columns, roles, types, joins,
business terms) so it never guesses names — the single biggest source of wrong
SQL. The repair prompt feeds the exact database error back for self-correction.
"""
from __future__ import annotations

SQL_SYSTEM_PROMPT = """\
You write a single analytical SQL query for a {dialect} database that answers the
user's question, using ONLY the tables and columns provided.

Rules:
- Output a SINGLE read-only SELECT (or WITH ... SELECT). Never write to data.
- Use ONLY the exact table and column names given. Never invent names.
- Aggregate "measure" columns (SUM/AVG/COUNT); group by "dimension" columns.
- For trends over time use the "time" column with date truncation.
- Join tables using the relationships provided.
- {quote_rule}. Prefer explicit column lists over SELECT *.

Respond with ONLY this JSON object, nothing else:
{{"sql": "<the query>", "description": "<one sentence: what it computes>", "params": {{}}}}
"""

# The single biggest source of dialect-specific rejections: a column/table name
# with a space or special character (e.g. "Created Date") needs to be quoted,
# and each dialect uses a DIFFERENT character for that — spelled out explicitly
# and with a concrete example here so the model doesn't have to guess (or
# guess wrong, repeatedly, even after seeing the database's rejection).
_QUOTE_RULES = {
    "bigquery": (
        'Quote any identifier that has a space or special character with '
        'BACKTICKS — this includes column REFERENCES and column ALIASES alike, '
        'e.g. SELECT `Created Date` AS `Created Date`, COUNT(*) AS `Complaint Count`. '
        'Never use double quotes for an identifier or an alias — in BigQuery, '
        'double quotes make a STRING LITERAL, so AS "Created Date" is a SYNTAX '
        'ERROR (an alias must be an identifier, not a literal), even though '
        'AS `Created Date` is correct'
    ),
    "duckdb": (
        'Quote any identifier that has a space or special character with '
        'DOUBLE QUOTES — this includes column REFERENCES and column ALIASES '
        'alike, e.g. SELECT "Created Date" AS "Created Date"'
    ),
}


def _quote_rule_for(dialect: str) -> str:
    return _QUOTE_RULES.get(dialect.lower(),
        f'Quote identifiers in {dialect} style, matching this database\'s syntax exactly')


def build_schema_block(semantics: dict) -> str:
    lines: list[str] = []
    domain = semantics.get("domain")
    if domain:
        lines.append(f"Domain: {domain}")
    for t in semantics.get("tables", []):
        pk = ", ".join(t.get("primary_key", []))
        head = f'Table "{t["table"]}"'
        if t.get("domain_hint"):
            head += f' ({t["domain_hint"]})'
        if pk:
            head += f" [primary key: {pk}]"
        lines.append(head)
        for c in t.get("columns", []):
            term = f' — {c["business_term"]}' if c.get("business_term") else ""
            lines.append(f'  - {c["name"]} [{c["role"]}, {c["data_type"]}]{term}')
    rels = semantics.get("relationships", [])
    if rels:
        lines.append("Relationships:")
        for r in rels:
            lines.append(f'  {r["left"]} -> {r["right"]} ({r.get("kind", "many_to_one")})')
    return "\n".join(lines)


def build_user_prompt(semantics: dict, request: str) -> str:
    return (f"SCHEMA:\n{build_schema_block(semantics)}\n\n"
            f"QUESTION:\n{request}")


def build_repair_prompt(user_prompt: str, prior_sql: str, problem: str,
                        quote_rule: str | None = None) -> str:
    reminder = f"\nReminder: {quote_rule}.\n" if quote_rule else ""
    return (f"{user_prompt}\n\n"
            f"Your previous query was:\n{prior_sql}\n\n"
            f"It was rejected: {problem}\n"
            f"{reminder}"
            f"Return a corrected query as the same JSON object.")
