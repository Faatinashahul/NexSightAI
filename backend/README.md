# DIOS Backend — Clean Architecture Core

Foundation for the Universal AI Decision Intelligence Platform. Built **local
first**: it runs fully offline on DuckDB + the local filesystem + JSON, and
migrates to BigQuery + Cloud Storage + Firestore by changing **one env var** —
no business-logic edits.

## The rule this enforces

```
        depends on                         implemented by
use-cases ─────────▶  ports (interfaces)  ◀─────────── adapters
& agents              (the only thing                  (swappable infra)
                       business logic sees)
```

Business logic imports from `app.ports`. It never imports an adapter and never
imports `duckdb`, `google.cloud`, or `httpx`. The composition root
(`app/config/container.py`) is the single place that knows both worlds exist.

## Layout

```
backend/app/
├── domain/         # vendor-neutral value objects (QueryResult, TableSchema, ...)
├── ports/          # the 4 interfaces — the contracts
│   ├── analytics_warehouse.py   query() · load_data() · get_schema()
│   ├── semantic_store.py        save_semantic() · get_semantic()
│   ├── file_storage.py          upload() · read()
│   └── llm_provider.py          generate()
├── application/    # use-cases (business logic) — depend on ports  [next modules]
├── adapters/       # concrete infra, imported lazily by the container
│   ├── warehouse/  duckdb_warehouse.py   | bigquery_warehouse.py
│   ├── semantic/   json_semantic_store.py| firestore_semantic_store.py
│   ├── storage/    local_file_storage.py | gcs_file_storage.py
│   └── llm/        local_llm_provider.py | gemini_provider.py
└── config/
    ├── settings.py    DIOS_ENV + per-adapter config
    └── container.py   composition root / DI
```

## Port → adapter matrix

| Port | Phase 1 (local) | Phase 2 (GCP) |
| --- | --- | --- |
| `AnalyticsWarehouse` | DuckDB | BigQuery |
| `SemanticStore` | JSON files | Firestore |
| `FileStorage` | local filesystem | Cloud Storage |
| `LLMProvider` | chosen by `DIOS_LLM_PROVIDER`, not by infra | same |

Infra (warehouse/storage/semantics) is selected by `DIOS_ENV`; the LLM is
selected **independently** by `DIOS_LLM_PROVIDER` (`gemini` \| `vertex` \| `local`),
so you can run local DuckDB infra with the Gemini API, and cloud BigQuery with
Vertex AI's advanced models. The default is Gemini via API key.

## Run locally

```bash
cd backend
pip install -e ".[dev]"      # local deps only; cloud SDKs are the optional [gcp] extra
pytest                       # 8 tests, fully offline — proves the abstraction works
cp .env.example .env
```

`pytest` loads a CSV into DuckDB and queries it **through the warehouse port**,
round-trips the JSON semantic store and local file storage, and asserts the
container wires local adapters without importing any cloud SDK.

For the AI step (schema understanding), set your Gemini key in `.env`:
`DIOS_LLM_PROVIDER=gemini` and `DIOS_GEMINI_API_KEY=...`. The pytest suite needs
no key — it uses a fake LLM and the heuristic fallback.

## Migrating to GCP (Phase 2)

```bash
pip install -e ".[gcp]"
# .env:
DIOS_ENV=gcp
DIOS_LLM_PROVIDER=vertex
DIOS_LLM_MODEL=gemini-2.5-pro          # the advanced model
DIOS_GCP_PROJECT=...   DIOS_GCS_BUCKET=...   DIOS_BQ_DATASET=...   DIOS_VERTEX_LOCATION=us-central1
```

That is the entire code-level migration for these four concerns. The cloud
adapters already implement the same contracts (see `adapters/*/`); the migration
module hardens them (cost guards, IAM, retries) and adds Cloud Run deploy.

## How later modules plug in

A use-case receives ports, never infra:

```python
class IngestionService:
    def __init__(self, storage: FileStorage, warehouse: AnalyticsWarehouse,
                 semantics: SemanticStore): ...
```

The container hands it `(LocalFileStorage, DuckDBWarehouse, JSONSemanticStore)`
locally and `(GCSFileStorage, BigQueryWarehouse, FirestoreSemanticStore)` in the
cloud — same service code both times. The ingestion logic written earlier (the
validation engine, the four-step flow) moves into `application/` and is
rewritten against these ports.
```
