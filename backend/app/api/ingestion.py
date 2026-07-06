"""HTTP API for ingestion.

  POST /v1/ingestion/files          upload a .csv / .xlsx, load it into the warehouse
  GET  /v1/ingestion/jobs/{id}      job status + validation report
  GET  /v1/data-sources/{id}        the loaded data-source record
  GET  /v1/data-sources/{id}/preview  first N rows from the warehouse (no AI)

Org identity is a dev stub (X-Org-Id header, defaults to "local"); real auth is
the security module. Processing is synchronous here — local loads are fast and
you want to see the result immediately. Large/cloud loads move to a background
worker later without changing this surface.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel

from app.config.container import Container, get_container
from app.domain.ingestion import IngestionJob, SourceType

router = APIRouter(prefix="/v1", tags=["ingestion"])


def require_org(x_org_id: str | None = Header(default=None)) -> str:
    return x_org_id or "local"


def _detect_type(filename: str | None) -> SourceType:
    name = (filename or "").lower()
    if not name or "." not in name:
        raise HTTPException(status_code=400, detail="File needs an extension")
    if not name.endswith((".csv", ".tsv", ".txt", ".json", ".ndjson",
                          ".parquet", ".pq", ".xlsx", ".xls", ".xlsm")):
        raise HTTPException(
            status_code=400,
            detail="Unsupported file type (expected csv, tsv, json, parquet, or excel)")
    return SourceType.from_filename(name)


@router.post("/ingestion/files", response_model=IngestionJob)
async def ingest_file(
    name: str = Form(...),
    file: UploadFile = File(...),
    org_id: str = Depends(require_org),
    container: Container = Depends(get_container),
) -> IngestionJob:
    source_type = _detect_type(file.filename)
    data = await file.read()
    limit = container.settings.max_upload_mb
    if len(data) > limit * 1024 * 1024:
        raise HTTPException(
            status_code=413,
            detail=(f"File is larger than the {limit} MB in-app limit. "
                    f"Upload it to Cloud Storage and register it instead "
                    f"(Settings → Large file), which loads it into BigQuery "
                    f"server-side with no size limit."))
    return container.ingestion_service.ingest_file(
        org_id=org_id, name=name, source_type=source_type,
        filename=file.filename or "upload", data=data, content_type=file.content_type)


class UrlIngestRequest(BaseModel):
    name: str
    url: str
    source_id: str | None = None      # set to refresh an existing source


@router.post("/ingestion/url", response_model=IngestionJob)
def ingest_url(body: UrlIngestRequest, org_id: str = Depends(require_org),
               container: Container = Depends(get_container)) -> IngestionJob:
    from app.application.url_ingestion import UrlIngestionError
    try:
        return container.url_ingestion.ingest_url(
            org_id=org_id, name=body.name, url=body.url, source_id=body.source_id)
    except UrlIngestionError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/ingestion/sources/{source_id}/refresh", response_model=IngestionJob)
def refresh_source(source_id: str, org_id: str = Depends(require_org),
                   container: Container = Depends(get_container)) -> IngestionJob:
    """Re-pull a live (URL) source into the same table, so its data updates."""
    ds = container.records.get_data_source(org_id, source_id)
    if ds is None:
        raise HTTPException(status_code=404, detail="Source not found")
    if ds.origin == "cloud" and ds.source_url:
        from app.domain import SourceFormat
        return container.ingestion_service.register_cloud_file(
            org_id=org_id, name=ds.name, source_uri=ds.source_url, source_format=SourceFormat.csv)
    if ds.origin != "url" or not ds.source_url:
        raise HTTPException(status_code=400, detail="Only live (URL/cloud) sources can be refreshed")
    from app.application.url_ingestion import UrlIngestionError
    try:
        return container.url_ingestion.ingest_url(
            org_id=org_id, name=ds.name, url=ds.source_url, source_id=ds.id)
    except UrlIngestionError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
class CloudRegisterRequest(BaseModel):
    name: str
    gcs_uri: str                      # gs://bucket/path/file.csv
    format: str = "csv"               # csv | parquet


@router.post("/ingestion/cloud", response_model=IngestionJob)
def register_cloud(body: CloudRegisterRequest, org_id: str = Depends(require_org),
                   container: Container = Depends(get_container)) -> IngestionJob:
    from app.domain import SourceFormat
    if not body.gcs_uri.startswith("gs://"):
        raise HTTPException(status_code=400, detail="Expected a gs:// URI")
    fmt = SourceFormat.parquet if body.format == "parquet" else SourceFormat.csv
    return container.ingestion_service.register_cloud_file(
        org_id=org_id, name=body.name, source_uri=body.gcs_uri, source_format=fmt)


@router.get("/ingestion/jobs/{job_id}", response_model=IngestionJob)
def get_job(job_id: str, org_id: str = Depends(require_org),
            container: Container = Depends(get_container)) -> IngestionJob:
    job = container.records.get_job(org_id, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.get("/data-sources/{ds_id}")
def get_data_source(ds_id: str, org_id: str = Depends(require_org),
                    container: Container = Depends(get_container)) -> dict:
    ds = container.records.get_data_source(org_id, ds_id)
    if ds is None:
        raise HTTPException(status_code=404, detail="Data source not found")
    return ds.model_dump(mode="json")


@router.get("/data-sources")
def list_data_sources(org_id: str = Depends(require_org),
                      container: Container = Depends(get_container)) -> dict:
    return {"data_sources": container.records.list_data_sources(org_id)}


@router.get("/data-sources/{ds_id}/preview")
def preview(ds_id: str, limit: int = 20, org_id: str = Depends(require_org),
            container: Container = Depends(get_container)) -> dict:
    ds = container.records.get_data_source(org_id, ds_id)
    if ds is None or not ds.table:
        raise HTTPException(status_code=404, detail="Data source not loaded")
    limit = max(1, min(limit, 500))
    # ds.table is a server-generated id (safe); runs through the warehouse port — no AI
    result = container.warehouse.query(f'SELECT * FROM "{ds.table}" LIMIT {limit}')
    return {"columns": result.columns, "rows": result.rows, "returned": result.row_count}
