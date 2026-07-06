"""The SQL agent's prompts must tell the model the EXACT quote character for
the active dialect (backticks for BigQuery, double quotes for DuckDB) — a
vague "quote in {dialect} style" instruction let the model keep using the
wrong character (double quotes) against BigQuery, which rejects it as a
string literal rather than an identifier."""
from app.application.sql_prompts import SQL_SYSTEM_PROMPT, _quote_rule_for, build_repair_prompt


def test_bigquery_prompt_explicitly_requires_backticks():
    system = SQL_SYSTEM_PROMPT.format(dialect="bigquery", quote_rule=_quote_rule_for("bigquery"))
    assert "BACKTICKS" in system
    assert "`Created Date`" in system
    assert "double quotes" in system.lower()   # explicitly warned against


def test_duckdb_prompt_requires_double_quotes():
    system = SQL_SYSTEM_PROMPT.format(dialect="duckdb", quote_rule=_quote_rule_for("duckdb"))
    assert "DOUBLE QUOTES" in system
    assert '"Created Date"' in system


def test_unknown_dialect_falls_back_gracefully():
    rule = _quote_rule_for("sqlite")
    assert "sqlite" in rule.lower()


def test_repair_prompt_reinforces_the_quote_rule():
    prompt = build_repair_prompt(
        "count complaints", 'SELECT COUNT(*) FROM t WHERE "Created Date" > 1',
        'Syntax error: Unexpected string literal "Created Date"',
        quote_rule=_quote_rule_for("bigquery"))
    assert "BACKTICKS" in prompt
    assert "Unexpected string literal" in prompt   # original error still included
