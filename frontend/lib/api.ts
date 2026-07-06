import type {
  AlertRule, AlertStatus, AssistantAnswer, CatalogEntry, Dataset, DashboardSummary,
  IngestionJob, NewAlert, RenderedDashboard, ResolvedDataset, Semantics, WidgetRequest,
} from "./types";

const BASE = "https://dios-api-674950872315.asia-south1.run.app/v1";
const ORG = "local";

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    headers: { "X-Org-Id": ORG, ...(init?.headers || {}) },
  });
  if (!res.ok) {
    let detail: string = res.statusText;
    try {
      const body = await res.json();
      const d = body?.detail;
      if (typeof d === "string") detail = d;
      else if (Array.isArray(d)) {
        // FastAPI validation errors: [{loc, msg, type}, ...]
        detail = d.map((e: { loc?: unknown[]; msg?: string }) =>
          e?.msg ? `${(e.loc ?? []).join(".")}: ${e.msg}` : JSON.stringify(e)).join("; ");
      } else if (d) detail = JSON.stringify(d);
    } catch { /* ignore, keep statusText */ }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

const json = (body: unknown): RequestInit => ({
  headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
});

export const api = {
  // datasets (source or group)
  listDatasets: () => req<{ datasets: Dataset[] }>("/datasets").then((r) => r.datasets),
  datasetTables: (id: string) => req<ResolvedDataset>(`/datasets/${id}/tables`),
  getSemantics: (id: string) => req<Semantics>(`/datasets/${id}/semantics`).catch(() => null),
  understand: (id: string) => req<Semantics>(`/datasets/${id}/understand`, { method: "POST" }),
  ask: (id: string, question: string, range?: { start: string | null; end: string | null } | null) =>
    req<AssistantAnswer>(`/datasets/${id}/ask`, { method: "POST",
      ...json({ question, start: range?.start ?? null, end: range?.end ?? null }) }),

  // groups
  createGroup: (name: string, member_ids: string[]) =>
    req<{ id: string }>("/groups", { method: "POST", ...json({ name, member_ids }) }),

  // ingestion
  uploadFile: (name: string, file: File) => {
    const form = new FormData();
    form.append("name", name); form.append("file", file);
    return req<IngestionJob>("/ingestion/files", { method: "POST", body: form });
  },
  ingestUrl: (name: string, url: string, source_id?: string) =>
    req<IngestionJob>("/ingestion/url", { method: "POST", ...json({ name, url, source_id }) }),
  registerCloud: (name: string, gcs_uri: string, format: string) =>
    req<IngestionJob>("/ingestion/cloud", { method: "POST", ...json({ name, gcs_uri, format }) }),

  // analytics agents (operate on rows the caller already has — no LLM)
  analyzeAnomalies: (columns: string[], rows: Record<string, unknown>[]) =>
    req<{ found: boolean; summary: string; baseline: number; value_column: string;
          anomalies: { label: string; value: number; score: number; direction: string }[] }>(
      "/analyze/anomalies", { method: "POST", ...json({ columns, rows }) }),
  forecastSeries: (columns: string[], rows: Record<string, unknown>[], periods: number) =>
    req<{ summary: string; slope: number; method: string; value_column: string;
          points: { label: string; value: number; projected: boolean }[] }>(
      "/analyze/forecast", { method: "POST", ...json({ columns, rows, periods }) }),
  rootCause: (datasetId: string, start: string, end: string, valueColumn: string, direction: string) => {
    const p = new URLSearchParams({ start, end, value_column: valueColumn, direction });
    return req<{ found: boolean; summary: string; recommendation: string;
                 drivers: { table: string; lift: number; period_count: number; detail: string }[] }>(
      `/datasets/${datasetId}/analyze/root-cause?${p.toString()}`, { method: "POST" });
  },

  // alerts
  listAlerts: () => req<AlertRule[]>("/alerts"),
  createAlert: (body: NewAlert) => req<AlertRule>("/alerts", { method: "POST", ...json(body) }),
  deleteAlert: (id: string) => req<{ deleted: string }>(`/alerts/${id}`, { method: "DELETE" }),
  refreshSource: (id: string) =>
    req<IngestionJob>(`/ingestion/sources/${id}/refresh`, { method: "POST" }),
  deleteDataset: (id: string) => req<{ deleted: string }>(`/datasets/${id}`, { method: "DELETE" }),
  deleteDashboard: (id: string) => req<{ deleted: string }>(`/dashboards/${id}`, { method: "DELETE" }),
  updateLayout: (dashId: string, positions: { id: string; x: number; y: number; w: number; h: number }[]) =>
    req<RenderedDashboard>(`/dashboards/${dashId}/layout`, { method: "PATCH", ...json({ positions }) }),
  alertStatus: (datasetId?: string, dashboardId?: string | null) => {
    const p = new URLSearchParams();
    if (datasetId) p.set("dataset_id", datasetId);
    if (dashboardId) p.set("dashboard_id", dashboardId);
    const qs = p.toString();
    return req<{ triggered: number; alerts: AlertStatus[] }>(`/alerts/status${qs ? `?${qs}` : ""}`);
  },

  // dashboards
  createDashboard: (id: string, request: string, title?: string) =>
    req<{ dashboard_id: string }>(`/datasets/${id}/dashboards`, { method: "POST", ...json({ request, title }) }),
  createBlank: (id: string, title: string) =>
    req<RenderedDashboard>(`/datasets/${id}/dashboards/blank`, { method: "POST", ...json({ title }) }),
  openDashboard: (dashId: string, range?: { start: string | null; end: string | null } | null) => {
    const p = new URLSearchParams();
    if (range?.start) p.set("start", range.start);
    if (range?.end) p.set("end", range.end);
    const qs = p.toString();
    return req<RenderedDashboard>(`/dashboards/${dashId}${qs ? `?${qs}` : ""}`);
  },
  listDashboards: () => req<{ dashboards: DashboardSummary[] }>("/dashboards").then((r) => r.dashboards),
  renameDashboard: (dashId: string, title: string) =>
    req<RenderedDashboard>(`/dashboards/${dashId}`, { method: "PATCH", ...json({ title }) }),

  // widgets
  getCatalog: () => req<{ catalog: CatalogEntry[] }>("/widgets/catalog").then((r) => r.catalog),
  addWidget: (dashId: string, widget: WidgetRequest) =>
    req<RenderedDashboard>(`/dashboards/${dashId}/widgets`, { method: "POST", ...json(widget) }),
  addAiWidget: (dashId: string, request: string, chartType?: string) =>
    req<RenderedDashboard>(`/dashboards/${dashId}/widgets/ai`, { method: "POST", ...json({ request, chart_type: chartType ?? null }) }),
  addDecisionWidget: (dashId: string, goal: string) =>
    req<RenderedDashboard>(`/dashboards/${dashId}/widgets/decision`, { method: "POST", ...json({ goal }) }),
  widgetInsight: (dashId: string, widgetId: string) =>
    req<{ insight: string }>(`/dashboards/${dashId}/widgets/${widgetId}/insight`).then((r) => r.insight),
  removeWidget: (dashId: string, widgetId: string) =>
    req<RenderedDashboard>(`/dashboards/${dashId}/widgets/${widgetId}`, { method: "DELETE" }),
};
