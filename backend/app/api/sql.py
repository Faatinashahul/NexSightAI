"""HTTP API for the SQL agent.

  POST /v1/data-sources/{id}/query   { "request": "total repair cost by ward" }

Generates a schema-grounded, validated query, runs it, and returns BOTH the SQL
and the result — so the query is always inspectable, never a black box.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from app.application.sql_agent import SqlGenerationError
from app.config.container import Container, get_container

router = APIRouter(prefix="/v1", tags=["sql"])


def require_org(x_org_id: str | None = Header(default=None)) -> str:
    return x_org_id or "local"


class NLQuery(BaseModel):
    request: str
    run: bool = True          # set False to generate + validate without executing


@router.post("/data-sources/{ds_id}/query")
def nl_query(ds_id: str, body: NLQuery, org_id: str = Depends(require_org),
             container: Container = Depends(get_container)) -> dict:
    ds = container.records.get_data_source(org_id, ds_id)
    if ds is None or not ds.table:
        raise HTTPException(status_code=404, detail="Data source not loaded")
    try:
        gq = container.sql_agent.generate(ds_id, body.request)
    except SqlGenerationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    out = {"sql": gq.sql, "description": gq.description,
           "referenced_tables": gq.referenced_tables}
    if body.run:
        result = container.warehouse.query(gq.sql)
        out |= {"columns": result.columns, "rows": result.rows,
                "row_count": result.row_count}
    return out
