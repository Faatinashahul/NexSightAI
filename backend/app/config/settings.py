"""Configuration. A single `DIOS_ENV` (local | gcp) flips the whole system
between Phase 1 and Phase 2; everything else is per-adapter detail.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["local", "gcp"]
LLMBackend = Literal["gemini", "vertex", "local"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DIOS_", env_file=".env", extra="ignore")

    # Infrastructure (warehouse / storage / semantics) — Phase 1 vs Phase 2.
    env: Environment = "local"

    # LLM backend — chosen INDEPENDENTLY of infra, so local infra can still use
    # Gemini. "gemini" = Google AI API key (great locally); "vertex" = Vertex AI
    # (cloud, ADC, advanced models); "local" = an Ollama/OpenAI-compatible server.
    llm_provider: LLMBackend = "gemini"
    llm_model: str = "gemini-2.5-flash"     # set to an advanced model (e.g. -pro) in cloud

    # --- local infra (Phase 1) ---
    local_storage_dir: str = "./var/storage"
    local_semantic_dir: str = "./var/semantics"
    duckdb_path: str = "./var/warehouse.duckdb"

    # --- gemini (API key) ---
    gemini_api_key: str = ""

    # --- ingestion limits ---
    # In-app uploads above this go through the direct Cloud Storage path instead
    # (browser upload can't stream multi-GB files; BigQuery loads them from GCS).
    max_upload_mb: int = 200

    # --- CORS (comma-separated origins allowed to call the API directly) ---
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # --- vertex AI ---
    vertex_location: str = "us-central1"     # uses gcp_project below + ADC

    # --- local LLM (optional Ollama / OpenAI-compatible) ---
    local_llm_base_url: str = "http://localhost:11434/v1"
    local_llm_model: str = "llama3.1"
    local_llm_api_key: str = "not-needed"

    # --- gcp infra (Phase 2) ---
    gcp_project: str = "dios-dev"
    gcs_bucket: str = "dios-dev-storage"
    bq_dataset: str = "dios"
    bq_location: str = "US"
    # Per-query cost safety cap. BigQuery charges ~$6.25/TB scanned, so this is
    # a guardrail against a runaway query, not a real budget limit — 50 GB
    # (~$0.31/query) comfortably covers profiling/understanding a large table
    # like a full year of open civic data, while still catching anything wildly
    # unbounded. Raise via DIOS_BQ_MAX_BYTES_BILLED_GB for bigger datasets.
    bq_max_bytes_billed_gb: int = 50


@lru_cache
def get_settings() -> Settings:
    return Settings()
