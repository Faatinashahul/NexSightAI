"use client";

import { useEffect, useState } from "react";
import type { AlertStatus, RenderedDashboard, Semantics, Widget } from "@/lib/types";
import { api } from "@/lib/api";
import { WidgetCard } from "./Widget";

interface Props {
  datasetId: string | null;
  semantics: Semantics | null;
  needsUnderstanding: boolean;
  understanding: boolean;
  onUnderstand: () => void;
  hasDataset: boolean;
  isGroup: boolean;
  graphs: Widget[];
  onClearGraphs: () => void;
  hidden: boolean;
  onToggle: () => void;
  // When set, we're viewing a SAVED DASHBOARD (not the AI Assistant): the
  // sidebar shows a per-dashboard Summary instead of raw schema Context, and
  // Alerts are filtered to only this dashboard's widgets.
  dashboardView: RenderedDashboard | null;
}

const ROLE_STYLE: Record<string, string> = {
  measure: "bg-sky-50 text-sky-700",
  dimension: "bg-teal-50 text-teal-700",
  time: "bg-amber-50 text-amber-700",
  identifier: "bg-slate-100 text-slate-600",
};

export function ContextPanel(props: Props) {
  const inDashboard = !!props.dashboardView;
  const [tab, setTab] = useState<"context" | "graphs" | "alerts">("context");
  const [triggered, setTriggered] = useState(0);
  const dashboardId = props.dashboardView?.dashboard_id ?? null;

  useEffect(() => {
    if (!props.datasetId) { setTriggered(0); return; }
    api.alertStatus(props.datasetId, dashboardId).then((r) => setTriggered(r.triggered)).catch(() => setTriggered(0));
  }, [props.datasetId, dashboardId]);

  // Graphs tab only makes sense for ad-hoc chat charts (AI Assistant), not a saved dashboard.
  useEffect(() => { if (inDashboard && tab === "graphs") setTab("context"); }, [inDashboard, tab]);

  if (props.hidden) {
    return (
      <button onClick={props.onToggle} title="Show panel"
        className="w-8 shrink-0 border-l border-line bg-surface text-muted hover:text-ink">‹</button>
    );
  }

  return (
    <aside className="hidden lg:flex w-[320px] shrink-0 flex-col border-l border-line bg-surface">
      <div className="flex items-center gap-2 px-3 py-2.5 border-b border-line">
        <div className="flex flex-1 gap-1 rounded-lg bg-canvas p-1">
          <TabBtn active={tab === "context"} onClick={() => setTab("context")}>
            {inDashboard ? "Summary" : "Context"}
          </TabBtn>
          {!inDashboard && (
            <TabBtn active={tab === "graphs"} onClick={() => setTab("graphs")}>
              Graphs{props.graphs.length > 0 ? ` · ${props.graphs.length}` : ""}
            </TabBtn>
          )}
          <TabBtn active={tab === "alerts"} onClick={() => setTab("alerts")}>
            Alerts{triggered > 0 ? ` · ${triggered}` : ""}
          </TabBtn>
        </div>
        <button onClick={props.onToggle} className="text-muted hover:text-ink px-1" title="Hide">›</button>
      </div>

      <div className="flex-1 overflow-y-auto px-4 py-4">
        {tab === "context" ? (
          inDashboard ? <SummaryTab dashboard={props.dashboardView!} /> : <ContextTab {...props} />
        ) : tab === "graphs" ? <GraphsTab {...props} />
          : <AlertsTab datasetId={props.datasetId} dashboardId={dashboardId}
              semantics={props.semantics} onCount={setTriggered} />}
      </div>
    </aside>
  );
}

function ContextTab(props: Props) {
  return (
    <div className="space-y-5">
      {!props.hasDataset && <p className="text-sm text-muted">Choose a dataset to begin.</p>}

      {props.hasDataset && props.needsUnderstanding && (
        <div className="rounded-lg border border-dashed border-line p-4 text-center">
          <p className="text-sm text-muted">This dataset hasn&apos;t been understood yet.</p>
          <button className="btn-primary mt-3 w-full" onClick={props.onUnderstand} disabled={props.understanding}>
            {props.understanding ? "Analyzing…" : "Run understanding"}
          </button>
        </div>
      )}

      {props.semantics && (
        <div className="space-y-4">
          {props.semantics.domain && (
            <div>
              <p className="eyebrow mb-1">Domain</p>
              <p className="text-sm font-medium text-ink">{props.semantics.domain}</p>
            </div>
          )}
          {props.semantics.tables.map((t) => (
            <div key={t.table}>
              <p className="eyebrow mb-1.5">{props.isGroup ? t.table : "Columns"}</p>
              <ul className="space-y-1">
                {t.columns.map((c) => (
                  <li key={c.name} className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs text-ink truncate" title={c.business_term ?? c.name}>{c.name}</span>
                    <span className={`shrink-0 rounded px-1.5 py-0.5 text-[10px] font-medium ${ROLE_STYLE[c.role] ?? ""}`}>{c.role}</span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
          {props.semantics.relationships && props.semantics.relationships.length > 0 && (
            <div>
              <p className="eyebrow mb-1.5">Relationships across files</p>
              <ul className="space-y-1">
                {props.semantics.relationships.map((r, i) => (
                  <li key={i} className="font-mono text-[11px] text-ink">
                    {r.left} <span className="text-muted">→</span> {r.right}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// --- per-dashboard summary: computed entirely from data already loaded with
// the dashboard (titles, rationale, decision notes) — no extra request, no LLM
// call, so it's instant and always available regardless of model quota.

function summarizeWidget(w: Widget): string {
  if (w.chart_type === "decision") return w.note ? `Recommends: ${w.note}` : "A decision recommendation.";
  if (w.rationale) return w.rationale;
  const x = w.encoding.x, y = w.encoding.y, value = w.encoding.value;
  if (w.chart_type === "kpi" && value) return `A single running total for ${value}.`;
  if (x && y) return `Shows ${y} broken down by ${x}.`;
  return `A ${w.chart_type} view of this data.`;
}

function SummaryTab({ dashboard }: { dashboard: RenderedDashboard }) {
  const widgets = dashboard.widgets;
  const decisions = widgets.filter((w) => w.chart_type === "decision" && w.note);
  const kinds = Array.from(new Set(widgets.map((w) => w.chart_type)));

  return (
    <div className="space-y-5">
      <div>
        <p className="eyebrow mb-1">This dashboard</p>
        <p className="text-sm leading-relaxed text-ink">
          <span className="font-medium">{dashboard.title}</span> has {widgets.length} widget
          {widgets.length === 1 ? "" : "s"}
          {kinds.length > 0 ? ` covering ${kinds.join(", ")} views` : ""} of{" "}
          {dashboard.domain ?? "this dataset"}.
        </p>
      </div>

      <div>
        <p className="eyebrow mb-1.5">What each widget shows</p>
        <ul className="space-y-2">
          {widgets.map((w) => (
            <li key={w.id} className="rounded-lg border border-line bg-canvas px-3 py-2">
              <p className="text-xs font-medium text-ink">{w.title}</p>
              <p className="mt-0.5 text-xs text-muted leading-relaxed">{summarizeWidget(w)}</p>
            </li>
          ))}
          {widgets.length === 0 && <p className="text-xs text-muted">No widgets yet.</p>}
        </ul>
      </div>

      <div>
        <p className="eyebrow mb-1.5">Recommendations</p>
        {decisions.length === 0 ? (
          <p className="text-xs text-muted">
            No decision widgets yet — add one (Add widget → Decision) with a goal to get a recommendation for this data.
          </p>
        ) : (
          <ul className="space-y-2">
            {decisions.map((w) => (
              <li key={w.id} className="rounded-lg border border-accent/20 bg-accent-soft/60 px-3 py-2 text-xs text-ink leading-relaxed">
                {w.note}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

function AlertsTab({ datasetId, dashboardId, semantics, onCount }: {
  datasetId: string | null; dashboardId: string | null; semantics: Semantics | null; onCount: (n: number) => void;
}) {
  const [alerts, setAlerts] = useState<AlertStatus[]>([]);
  const [adding, setAdding] = useState(false);
  const measures = (semantics?.tables.flatMap((t) => t.columns) ?? [])
    .filter((c) => c.role === "measure").map((c) => c.name);

  async function refresh() {
    if (!datasetId) return;
    try {
      const r = await api.alertStatus(datasetId, dashboardId);
      setAlerts(r.alerts); onCount(r.triggered);
    } catch { /* ignore */ }
  }
  useEffect(() => { refresh(); /* eslint-disable-next-line */ }, [datasetId, dashboardId]);

  if (!datasetId) return <p className="text-sm text-muted">Choose a dataset to set alerts.</p>;

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <p className="eyebrow">{dashboardId ? "This dashboard's alerts" : "Recent alerts"}</p>
        <button className="text-[11px] font-medium text-accent hover:underline" onClick={() => setAdding((v) => !v)}>
          {adding ? "cancel" : "+ set alert"}
        </button>
      </div>

      {adding && <AlertForm datasetId={datasetId} dashboardId={dashboardId} measures={measures}
        onDone={() => { setAdding(false); refresh(); }} />}

      {alerts.length === 0 ? (
        <p className="text-xs text-muted">
          {dashboardId ? "No alerts on this dashboard's widgets yet." : "No alerts yet."}
        </p>
      ) : (
        <ul className="space-y-2">
          {alerts.map((a) => (
            <li key={a.id} className={`rounded-lg border-l-4 px-3 py-2 text-xs ${a.triggered
              ? "border-rose-500 bg-rose-50/60" : "border-line bg-canvas"}`}>
              <div className="flex items-center justify-between">
                <span className={`font-medium ${a.triggered ? "text-rose-800" : "text-ink"}`}>
                  {a.triggered ? "⚠ " : ""}{a.name}
                </span>
                <button className="text-muted hover:text-rose-500"
                  onClick={async () => { await api.deleteAlert(a.id); refresh(); }}>×</button>
              </div>
              {a.widget_title && <p className="text-[10px] text-muted">on widget · {a.widget_title}</p>}
              {a.description ? (
                <p className="mt-0.5 text-[11px] text-muted italic">&ldquo;{a.description}&rdquo;</p>
              ) : (
                <p className="mt-0.5 font-mono text-[11px] text-muted">
                  {a.value} {a.op} {a.threshold} {a.triggered ? "→ triggered" : "→ ok"}
                </p>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function AlertForm({ datasetId, dashboardId, measures, onDone }: {
  datasetId: string; dashboardId: string | null; measures: string[]; onDone: () => void;
}) {
  const [mode, setMode] = useState<"nl" | "threshold">("nl");
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [agg, setAgg] = useState<"count" | "sum" | "avg" | "max" | "min">("count");
  const [column, setColumn] = useState<string>(measures[0] ?? "");
  const [op, setOp] = useState<">" | ">=" | "<" | "<=" | "==">(">");
  const [threshold, setThreshold] = useState("0");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save() {
    setBusy(true); setError(null);
    try {
      if (mode === "nl") {
        if (!description.trim()) { setError("Describe the condition first."); return; }
        await api.createAlert({
          dataset_id: datasetId, dashboard_id: dashboardId,
          name: name || description.slice(0, 60), description: description.trim(),
        });
      } else {
        await api.createAlert({
          dataset_id: datasetId, dashboard_id: dashboardId,
          name: name || `${agg} ${op} ${threshold}`, agg,
          column: agg === "count" ? null : (column || null), op, threshold: Number(threshold) || 0,
        });
      }
      onDone();
    } catch (e) {
      setError((e as Error).message || "Couldn't create that alert.");
    } finally { setBusy(false); }
  }

  return (
    <div className="rounded-lg border border-line p-3 space-y-2 bg-canvas">
      <div className="flex gap-1 rounded-lg bg-surface p-0.5">
        <button onClick={() => setMode("nl")}
          className={`flex-1 rounded-md py-1 text-[11px] font-medium ${mode === "nl" ? "bg-accent-soft text-accent-ink" : "text-muted"}`}>
          Describe it
        </button>
        <button onClick={() => setMode("threshold")}
          className={`flex-1 rounded-md py-1 text-[11px] font-medium ${mode === "threshold" ? "bg-accent-soft text-accent-ink" : "text-muted"}`}>
          Threshold
        </button>
      </div>

      <input className="w-full rounded border border-line px-2 py-1 text-xs" placeholder="Alert name (optional)"
        value={name} onChange={(e) => setName(e.target.value)} />

      {mode === "nl" ? (
        <textarea rows={2} className="w-full rounded border border-line px-2 py-1.5 text-xs"
          placeholder='e.g. "alert me if noise complaints spike compared to last month"'
          value={description} onChange={(e) => setDescription(e.target.value)} />
      ) : (
        <>
          <div className="flex gap-1">
            <select className="rounded border border-line px-1.5 py-1 text-xs" value={agg}
              onChange={(e) => setAgg(e.target.value as typeof agg)}>
              {["count", "sum", "avg", "max", "min"].map((a) => <option key={a}>{a}</option>)}
            </select>
            {agg !== "count" && (
              <select className="flex-1 rounded border border-line px-1.5 py-1 text-xs" value={column}
                onChange={(e) => setColumn(e.target.value)}>
                {measures.length === 0 && <option value="">(no measures)</option>}
                {measures.map((m) => <option key={m}>{m}</option>)}
              </select>
            )}
          </div>
          <div className="flex gap-1">
            <select className="rounded border border-line px-1.5 py-1 text-xs" value={op}
              onChange={(e) => setOp(e.target.value as typeof op)}>
              {[">", ">=", "<", "<=", "=="].map((o) => <option key={o}>{o}</option>)}
            </select>
            <input type="number" className="flex-1 rounded border border-line px-2 py-1 text-xs" placeholder="threshold"
              value={threshold} onChange={(e) => setThreshold(e.target.value)} />
          </div>
        </>
      )}

      {error && <p className="text-[11px] text-rose-600">{error}</p>}
      <button className="btn-primary w-full !py-1 text-xs" disabled={busy} onClick={save}>
        {busy ? (mode === "nl" ? "Building check…" : "Saving…") : "Create alert"}
      </button>
    </div>
  );
}

function GraphsTab(props: Props) {
  if (props.graphs.length === 0) {
    return <p className="text-sm text-muted">Charts the assistant generates will appear here.</p>;
  }
  return (
    <div className="space-y-3">
      <div className="flex justify-end">
        <button className="text-[11px] text-muted hover:text-ink" onClick={props.onClearGraphs}>new chat</button>
      </div>
      {props.graphs.map((g) => <WidgetCard key={g.id} widget={g} datasetId={props.datasetId ?? undefined} />)}
    </div>
  );
}

function TabBtn({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button onClick={onClick}
      className={`flex-1 rounded-md px-2.5 py-1 text-xs transition-colors ${
        active ? "bg-surface shadow-card text-ink font-medium" : "text-muted hover:text-ink"}`}>
      {children}
    </button>
  );
}
