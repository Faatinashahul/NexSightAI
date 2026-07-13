# NexSightAI

**An AI-native Decision Intelligence Platform** that turns raw, scattered data — from any community or organization — into clear decisions, not just dashboards.

Upload data → understand it automatically → ask questions in plain English → get anomaly explanations, forecasts, and recommended actions. Built with Clean Architecture so the same core runs locally in development and on Google Cloud in production, switched with a single configuration flag.

---

## Table of contents

- [Overview](#overview)
- [Key features](#key-features)
- [The ten agents](#the-ten-agents)
- [Architecture](#architecture)
- [Tech stack](#tech-stack)
- [Project structure](#project-structure)
- [Getting started (local)](#getting-started-local)
- [Configuration](#configuration)
- [Deploying to Google Cloud](#deploying-to-google-cloud)
- [Testing](#testing)
- [Proven across domains](#proven-across-domains)
- [Roadmap](#roadmap)

---

## Overview

Modern organizations generate huge amounts of data — from public services, healthcare, transportation, utilities, and citizen feedback — but most of it never turns into a decision. The data exists; the insight doesn't. Most analytics tools stop at a dashboard: they show *what* happened but never *why*, and they leave interpretation and action entirely to the viewer.

**NexSightAI closes that loop.** A non-technical stakeholder can upload a file, ask a question in plain English, and get back an answer, an explanation of *why* it happened, a forecast of what's coming next, and a recommended action — cutting the time from raw data to a real decision from days to minutes.

## Key features

- **Multi-source ingestion** — CSV, TSV, JSON (including nested/semi-structured data), Excel, Parquet, live URLs/APIs with refresh, and gigabyte-scale files loaded directly into BigQuery via Cloud Storage.
- **Automatic understanding** — profiles every column and infers roles (dimension/measure/time/identifier), business terms, domain, and cross-file relationships, with a deterministic fallback if the LLM is unavailable.
- **Natural-language Ask** — plain-English questions become validated SQL, run against the warehouse, and return an answer, a data table, and a chart. Supports compound multi-part questions and a global date-range filter.
- **One-prompt dashboards** — describe a dashboard in a sentence and the planner agent designs and builds every widget.
- **Anomaly detection with root cause** — flags statistically unusual points in any series and automatically scans related tables in the same time window to find the actual driver.
- **Forecasting** — a transparent, adjustable-horizon trend projection drawn directly on the chart.
- **Decision widgets** — give the system a goal and it returns a data-grounded recommendation.
- **Natural-language alerts** — describe a condition in plain English (e.g. *"alert me if noise complaints spike compared to last month"*); the system builds and validates a check once, then evaluates it with no further AI calls.
- **Data Sources hub** — upload, refresh, or delete any source; live vs. stored status at a glance.
- **Drag-and-resize dashboards** with per-widget focus mode, plus a floating assistant chatbot available on every page.
- **Mode-aware context panel** — schema details in the AI Assistant view; a plain-English dashboard summary and its recommendations when viewing a saved dashboard.

## The ten agents

Every agent is **deterministic at its core** (statistics, validated SQL, rule-based logic), with the LLM layered on top for narration and language understanding. This means the platform keeps working reliably even when model quota is limited.

| Agent | Responsibility |
|---|---|
| **SQL** | Turns a natural-language question into validated, dialect-correct SQL, with an automatic repair loop on failure. |
| **Planner** | Designs a full multi-widget dashboard from a single natural-language prompt. |
| **Understanding** | Profiles tables and infers column roles, business terms, domain, and relationships. |
| **Insight** | Explains what a result actually shows, in plain language. |
| **Decision** | Turns a stated goal into a concrete, data-grounded recommendation. |
| **Anomaly** | Flags statistically unusual points in a series using a robust z-score. |
| **Forecast** | Projects a series forward with a transparent linear-trend model. |
| **Root-cause** | Scans sibling tables for a time-correlated driver behind an anomaly. |
| **Recommendation** | Suggests a corrective or reinforcing action based on a detected pattern. |
| **Alerts** | Evaluates threshold or natural-language conditions and maintains a live "recent alerts" feed. |

## Architecture

NexSightAI is built with **Clean Architecture (Ports & Adapters)**. The domain and application layers never depend on any specific database, storage system, or LLM provider — they depend only on small interfaces ("ports"). Concrete implementations ("adapters") are swapped in entirely by configuration.

```
Frontend (Next.js / React)
        │
        ▼
API layer (FastAPI)
        │
        ▼
Application layer — 10 agents (deterministic core + optional LLM narration)
        │
        ▼
Ports (interfaces) — Warehouse · Storage · Semantic Store · LLM Provider
        │
   ┌────┴────┐
   ▼         ▼
Local dev   Google Cloud (production)
DuckDB      BigQuery
Local disk  Cloud Storage
JSON files  Firestore
Local LLM   Gemini (Vertex-swappable) on Cloud Run
```

One environment variable (`DIOS_ENV` / `DIOS_LLM_PROVIDER`) decides which adapters are wired in at startup — no code changes required to move from a laptop to production.

## Tech stack

**Backend:** Python, FastAPI, Pydantic, sqlglot (dialect-aware SQL validation/normalization)
**Frontend:** Next.js, React, TypeScript, Tailwind CSS, Recharts, react-grid-layout
**Data platform:** BigQuery (warehouse), Cloud Storage (file staging and large-file loads), Firestore (semantic layer and dashboard persistence)
**Compute:** Cloud Run (backend and frontend, scale-to-zero)
**AI:** Gemini (natural-language-to-SQL, schema understanding, recommendations, narration) — swappable for Vertex AI via a single config flag, since the LLM sits behind its own port
**Local development:** DuckDB, local filesystem storage, JSON-based semantic store, optional local/Ollama LLM
**Acceleration path:** NVIDIA RAPIDS / cuDF (`cudf.pandas`) designed in as a drop-in GPU acceleration option for profiling very large local dataframes ahead of the BigQuery load step

## Project structure

```
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI routers (ingestion, datasets, dashboards, analysis, alerts)
│   │   ├── application/    # The 10 agents + services (SQL agent, planner, alerts, etc.)
│   │   ├── domain/         # Core models (dataset, dashboard, alert, ingestion, query)
│   │   ├── ports/          # Abstract interfaces (Warehouse, Storage, SemanticStore, LLMProvider)
│   │   ├── adapters/       # Concrete implementations (DuckDB/BigQuery, local/GCS, JSON/Firestore, local/Gemini/Vertex)
│   │   └── config/         # Settings and the composition-root container
│   └── tests/               # pytest suite (unit + integration, offline-first)
├── frontend/
│   ├── app/                 # Next.js app router pages
│   ├── components/          # TopBar, DashboardCanvas, Widget, ContextPanel, DataSourcesView, ChatBot, etc.
│   └── lib/                 # API client, types, date-range and split-question utilities
└── DEPLOY.md
```

## Getting started (local)

**Backend**

```bash
cd backend
pip install -r requirements.txt --break-system-packages
```

Create `backend/.env`:

```
DIOS_ENV=local
DIOS_LLM_PROVIDER=gemini
DIOS_GEMINI_API_KEY=your_key_here
```

```bash
uvicorn app.main:app --reload --port 8000
```

**Frontend**

```bash
cd frontend
npm install
echo 'DIOS_API_URL=http://localhost:8000' > .env.local
npm run dev
```

Open `http://localhost:3000`. In local mode, data is stored in DuckDB and the local filesystem — no cloud account required to try the platform end to end.

## Configuration

Two independent settings control everything:

| Variable | Values | Controls |
|---|---|---|
| `DIOS_ENV` | `local` \| `gcp` | Warehouse, file storage, and semantic store (DuckDB/local/JSON vs. BigQuery/Cloud Storage/Firestore) |
| `DIOS_LLM_PROVIDER` | `local` \| `gemini` \| `vertex` | Which LLM backend powers natural language and recommendations |

Because these are independent, you can run local infrastructure with a cloud LLM, or vice versa, during development.

Key GCP variables (when `DIOS_ENV=gcp`): `DIOS_GCP_PROJECT`, `DIOS_GCS_BUCKET`, `DIOS_BQ_DATASET`, `DIOS_BQ_LOCATION`, `DIOS_VERTEX_LOCATION`, `DIOS_LLM_MODEL`, `DIOS_GEMINI_API_KEY`, `DIOS_BQ_MAX_BYTES_BILLED_GB` (per-query cost safety cap, default 50 GB).

## Deploying to Google Cloud

```bash
export PROJECT_ID=your-project-id
export REGION=your-region
export BUCKET=${PROJECT_ID}-dios
export SA=dios-sa@${PROJECT_ID}.iam.gserviceaccount.com

# Backend
gcloud run deploy dios-api --source backend --region $REGION \
  --service-account $SA --allow-unauthenticated \
  --set-env-vars DIOS_ENV=gcp,DIOS_LLM_PROVIDER=gemini,DIOS_GEMINI_API_KEY=YOUR_KEY,DIOS_GCP_PROJECT=$PROJECT_ID,DIOS_GCS_BUCKET=$BUCKET,DIOS_BQ_DATASET=dios,DIOS_BQ_LOCATION=$REGION,DIOS_LLM_MODEL=gemini-2.0-flash

# Frontend
gcloud run deploy dios-web --source frontend --region $REGION --allow-unauthenticated \
  --set-env-vars DIOS_API_URL=https://<your-backend-url>
```

Both services scale to zero when idle and back up automatically on the next request. See `DEPLOY.md` for the full setup (bucket, dataset, and service-account provisioning) and troubleshooting notes.

## Testing

```bash
cd backend
python -m pytest -q
```

The suite runs entirely offline against local adapters (DuckDB + a fake LLM), covering ingestion, the SQL agent's validation/repair loop, understanding, dashboards, and every analytics agent (anomaly, forecast, root-cause, recommendation, alerts).

## Proven across domains

The same platform, with zero code changes, was successfully run against two very different real-world datasets:

- **Hospital operations data** — doctors, patients, visits, and prescriptions, joined across files.
- **New York City's live 311 civic service-request feed** — a gigabyte-scale, real-world open dataset with messy, real column names.

This was a deliberate test of the platform's core claim: it isn't built for one industry, it's a general-purpose decision intelligence layer for any organization with operational data.

## Roadmap

- Background-scheduled alert evaluation (currently evaluated on demand)
- Multi-tenant Cloud Storage support for external users' own buckets
- Deeper NVIDIA RAPIDS integration for GPU-accelerated large-scale profiling
- Expanded correlation/pattern-surfacing agent

---

Built for the **Gen AI Academy — APAC Edition** hackathon.
