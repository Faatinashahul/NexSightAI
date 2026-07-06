# DIOS Frontend

The workspace UI for the Decision Intelligence Platform.

## Layout

```
 ┌──────────────────────────────────────────────────────────────┐
 │ DIOS · [dataset selector ▾] ........................ [⚙ settings]│
 │ [AI Assistant] [dashboard tabs…] [+]                          │
 ├───────────────┬───────────────────────────────┬──────────────┤
 │ Previous chats│   Ask anything (assistant)     │  Sidebar ‹    │
 │ (per dataset) │   — or a dashboard's widgets   │  understanding│
 │  + New chat   │                                │  + graphs     │
 └───────────────┴───────────────────────────────┴──────────────┘
```

- **Dataset selector** (top bar) scopes everything — pick a dataset and its tabs,
  dashboards, and chats all switch with it. A dataset is one file or several files
  combined.
- **Settings (⚙)** holds all data management: multi-file upload (CSV, TSV, JSON,
  Parquet, Excel) and combining files into a dataset.
- **AI Assistant** tab is the home: ask anything, get an answer + data, and any
  chart lands in the collapsible right sidebar. Chats are saved per dataset under
  **Previous chats**.
- **Dashboards** are built via **+ New** (Custom empty, or AI-assisted from a
  prompt), then edited with **+ Add widget** (Custom / AI / Decision). Every widget
  has ⓘ (why this widget) and ✦ (what the data shows), plus a `sql` reveal.
- The right **sidebar** collapses with the ‹ / › toggle.

## Run it

```bash
cd ../backend && uvicorn app.main:app --reload --port 8000
npm install && npm run dev          # http://localhost:3000
```

`next.config.js` proxies `/api/*` to the backend (set `DIOS_API_URL` to change).

## Tech

Next.js 14 (App Router) · TypeScript · Tailwind · Recharts. Chat history is kept
in the browser (localStorage) per dataset; the typed API client is `lib/api.ts`.
