"use client";

import { useState } from "react";
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Line, LineChart, Pie,
  PieChart, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis,
} from "recharts";
import type { Widget } from "@/lib/types";
import { api } from "@/lib/api";

const COLORS = ["#0284c7", "#14b8a6", "#f59e0b", "#f43f5e", "#0ea5e9", "#8b5cf6"];

function fmt(n: unknown): string {
  if (typeof n === "number") return n.toLocaleString();
  return String(n ?? "");
}

interface Props {
  widget: Widget;
  datasetId?: string;
  dashboardId?: string | null;
  big?: boolean;
  fillHeight?: boolean;
  dragHandle?: boolean;
  onExpand?: () => void;
  onRemove?: (id: string) => void;
  onInsight?: (id: string) => Promise<string>;
}

export function WidgetCard({ widget, datasetId, dashboardId, big, fillHeight, dragHandle, onExpand, onRemove, onInsight }: Props) {
  const [panel, setPanel] = useState<"none" | "sql" | "why" | "insight" | "anomalies" | "forecast" | "alert">("none");
  const [insight, setInsight] = useState<string | null>(null);
  const [loadingInsight, setLoadingInsight] = useState(false);
  const [anomaly, setAnomaly] = useState<Awaited<ReturnType<typeof api.analyzeAnomalies>> | null>(null);
  const [fc, setFc] = useState<Awaited<ReturnType<typeof api.forecastSeries>> | null>(null);
  const [fcPeriods, setFcPeriods] = useState(3);
  const [cause, setCause] = useState<Awaited<ReturnType<typeof api.rootCause>> | null>(null);
  const [causeBusy, setCauseBusy] = useState(false);
  const [alertSaved, setAlertSaved] = useState(false);
  const [busy, setBusy] = useState(false);
  const span = Math.min(widget.grid?.w ?? (widget.chart_type === "kpi" ? 3 : 6), 12);
  const analyzable = ["line", "area", "bar", "hbar"].includes(widget.chart_type) && (widget.rows?.length ?? 0) >= 3;

  function toggle(p: "sql" | "why" | "insight") {
    setPanel((cur) => (cur === p ? "none" : p));
  }

  async function openAnomalies() {
    if (panel === "anomalies") { setPanel("none"); return; }
    setPanel("anomalies");
    if (anomaly === null) {
      setBusy(true);
      try { setAnomaly(await api.analyzeAnomalies(widget.columns, widget.rows)); }
      catch { /* leave null */ }
      finally { setBusy(false); }
    }
  }

  async function openForecast(periods = fcPeriods) {
    if (panel === "forecast" && periods === fcPeriods) { setPanel("none"); return; }
    setPanel("forecast");
    setBusy(true);
    try { setFc(await api.forecastSeries(widget.columns, widget.rows, periods)); }
    catch { setFc(null); }
    finally { setBusy(false); }
  }

  async function findCause() {
    if (!anomaly || !datasetId) return;
    const dates = anomaly.anomalies.map((a) => a.label).filter((l) => /^\d{4}-\d{2}/.test(l)).sort();
    if (dates.length === 0) return;
    setCauseBusy(true);
    try {
      setCause(await api.rootCause(datasetId, dates[0].slice(0, 10),
        dates[dates.length - 1].length >= 10 ? dates[dates.length - 1] : `${dates[dates.length - 1]}-28`,
        anomaly.value_column, anomaly.anomalies[0].direction));
    } catch { /* leave null */ }
    finally { setCauseBusy(false); }
  }

  async function openInsight() {
    if (panel === "insight") { setPanel("none"); return; }
    setPanel("insight");
    if (insight === null && onInsight) {
      setLoadingInsight(true);
      try { setInsight(await onInsight(widget.id)); }
      catch { setInsight("Couldn't generate an insight right now."); }
      finally { setLoadingInsight(false); }
    }
  }

  return (
    <div className={`card flex flex-col overflow-hidden ${fillHeight ? "h-full" : ""}`}
      style={fillHeight ? undefined : { gridColumn: `span ${span}` }}>
      <header className="flex items-center justify-between gap-2 px-4 pt-3 pb-2">
        <div className={`flex min-w-0 items-center gap-1.5 ${dragHandle ? "widget-drag-handle cursor-move" : ""}`}>
          {dragHandle && <span className="shrink-0 text-muted select-none" title="Drag to move">⠿</span>}
          <h3 className="text-sm font-semibold text-ink truncate">{widget.title}</h3>
        </div>
        <div className="flex items-center gap-2 shrink-0 text-muted">
          {widget.rationale && (
            <button onClick={() => toggle("why")} title="Why this widget"
              className={`text-xs ${panel === "why" ? "text-accent" : "hover:text-accent"}`}>ⓘ</button>
          )}
          {onInsight && (
            <button onClick={openInsight} title="What the data shows"
              className={`text-xs ${panel === "insight" ? "text-accent" : "hover:text-accent"}`}>✦</button>
          )}
          {widget.sql && (
            <button onClick={() => toggle("sql")} title="Show SQL"
              className={`text-[11px] font-mono ${panel === "sql" ? "text-accent" : "hover:text-accent"}`}>sql</button>
          )}
          {analyzable && (
            <button onClick={openAnomalies} title="Find anomalies"
              className={`text-[11px] ${panel === "anomalies" ? "text-accent" : "hover:text-accent"}`}>⚠ anomalies</button>
          )}
          {analyzable && (
            <button onClick={() => openForecast()} title="Forecast"
              className={`text-[11px] ${panel === "forecast" ? "text-accent" : "hover:text-accent"}`}>📈 forecast</button>
          )}
          {datasetId && (
            <button onClick={() => setPanel((p) => (p === "alert" ? "none" : "alert"))} title="Set alert"
              className={`text-[11px] ${panel === "alert" ? "text-accent" : "hover:text-accent"}`}>🔔 alert</button>
          )}
          {onExpand && (
            <button onClick={onExpand} title="Expand"
              className="text-[11px] text-muted hover:text-accent">⤢</button>
          )}
          {onRemove && (
            <button onClick={() => onRemove(widget.id)} title="Remove"
              className="text-sm leading-none hover:text-rose-500">×</button>
          )}
        </div>
      </header>

      {panel !== "none" && (
        <button onClick={() => setPanel("none")}
          className="mx-4 mt-1 self-start text-[11px] font-medium text-accent hover:underline">
          ← back to chart
        </button>
      )}
      {panel === "why" && (
        <Note tone="why">{widget.rationale}</Note>
      )}
      {panel === "insight" && (
        <Note tone="insight">{loadingInsight ? "Reading the data…" : insight}</Note>
      )}
      {panel === "sql" && widget.sql && (
        <pre className="mx-4 mb-3 overflow-auto rounded-lg bg-ink/95 p-3 text-[11px]
                        leading-relaxed text-slate-100 font-mono">{widget.sql}</pre>
      )}
      {panel === "anomalies" && (
        <div className="mx-4 mb-3">
          {busy ? <p className="text-xs text-muted">Scanning for anomalies…</p> : anomaly ? (
            <div className={`rounded-lg border px-3 py-2 text-xs ${anomaly.found
              ? "border-rose-100 bg-rose-50/60 text-rose-900" : "border-teal-100 bg-teal-50/60 text-teal-900"}`}>
              <p className="font-semibold mb-1">{anomaly.found ? "⚠ Anomalies" : "✓ No anomalies"}</p>
              <p className="leading-relaxed">{anomaly.summary}</p>
              {anomaly.anomalies.length > 0 && (
                <ul className="mt-2 space-y-0.5">
                  {anomaly.anomalies.map((a, i) => (
                    <li key={i} className="flex justify-between font-mono">
                      <span>{a.label}</span>
                      <span>{fmt(a.value)} · {a.direction === "high" ? "▲" : "▼"}</span>
                    </li>
                  ))}
                </ul>
              )}
              {anomaly.found && datasetId && !cause && (
                <button onClick={findCause} disabled={causeBusy}
                  className="mt-2 rounded-lg bg-white/70 px-2.5 py-1 text-[11px] font-medium text-rose-800 border border-rose-200 hover:bg-white">
                  {causeBusy ? "Tracing…" : "🔍 find the cause"}
                </button>
              )}
              {cause && (
                <div className="mt-2 rounded-lg border border-amber-200 bg-amber-50/80 px-2.5 py-2 text-amber-900">
                  <p className="font-semibold">Likely cause</p>
                  <p className="leading-relaxed">{cause.summary}</p>
                  {cause.drivers.map((d, i) => (
                    <p key={i} className="mt-1 font-mono text-[11px]">↳ {d.table} · {d.lift}× · {d.detail}</p>
                  ))}
                  {cause.recommendation && (
                    <p className="mt-2"><span className="font-semibold">Recommendation · </span>{cause.recommendation}</p>
                  )}
                </div>
              )}
            </div>
          ) : <p className="text-xs text-muted">Couldn&apos;t analyze this series.</p>}
        </div>
      )}
      {panel === "forecast" && (
        <div className="mx-4 mb-3">
          {busy ? <p className="text-xs text-muted">Projecting…</p> : fc ? (
            <>
              <div className="mb-2 flex items-center gap-2 text-xs text-muted">
                <span>Forecast next</span>
                <input type="number" min={1} max={24} value={fcPeriods}
                  onChange={(e) => setFcPeriods(Math.max(1, Math.min(24, Number(e.target.value) || 1)))}
                  className="w-14 rounded border border-line px-1.5 py-0.5 text-xs" />
                <span>periods</span>
                <button className="rounded border border-line px-2 py-0.5 text-xs font-medium text-accent hover:bg-accent-soft"
                  onClick={() => openForecast(fcPeriods)}>Update</button>
              </div>
              <div className="rounded-lg border border-sky-100 bg-sky-50/60 px-3 py-2 text-xs text-sky-900">
                <span className="font-semibold">Forecast · </span>{fc.summary}
              </div>
              <ForecastChart points={fc.points} />
            </>
          ) : <p className="text-xs text-muted">Couldn&apos;t forecast this series.</p>}
        </div>
      )}
      {panel === "alert" && datasetId && (
        <div className="mx-4 mb-3">
          {alertSaved ? (
            <div className="rounded-lg border border-emerald-200 bg-emerald-50/70 px-3 py-2 text-xs text-emerald-800">
              ✓ Alert set on “{widget.title}”. Watch it in the sidebar → Alerts.
            </div>
          ) : (
            <WidgetAlertForm widget={widget} datasetId={datasetId} dashboardId={dashboardId} onSaved={() => setAlertSaved(true)} />
          )}
        </div>
      )}
      {panel === "none" && (
        <div className="px-2 pb-3 flex-1 min-h-0">
          {renderBody(widget, big ? 360 : fillHeight ? "100%" : 200, !!fillHeight)}
        </div>
      )}
    </div>
  );
}

function WidgetAlertForm({ widget, datasetId, dashboardId, onSaved }: {
  widget: Widget; datasetId: string; dashboardId?: string | null; onSaved: () => void;
}) {
  const [op, setOp] = useState<">" | ">=" | "<" | "<=" | "==">(">");
  const [threshold, setThreshold] = useState("0");
  const [busy, setBusy] = useState(false);
  async function save() {
    setBusy(true);
    try {
      await api.createAlert({
        dataset_id: datasetId, dashboard_id: dashboardId ?? null, name: widget.title,
        agg: "count", column: null, op,
        threshold: Number(threshold) || 0, metric_sql: widget.sql ?? null, widget_title: widget.title,
      });
      onSaved();
    } finally { setBusy(false); }
  }
  return (
    <div className="rounded-lg border border-line bg-canvas p-3 text-xs">
      <p className="text-muted mb-2">Alert me when this widget&apos;s value is</p>
      <div className="flex items-center gap-1.5">
        <select className="rounded border border-line px-1.5 py-1" value={op}
          onChange={(e) => setOp(e.target.value as typeof op)}>
          {[">", ">=", "<", "<=", "=="].map((o) => <option key={o}>{o}</option>)}
        </select>
        <input type="number" className="w-24 rounded border border-line px-2 py-1" placeholder="threshold"
          value={threshold} onChange={(e) => setThreshold(e.target.value)} />
        <button className="btn-primary !py-1 !px-3" disabled={busy} onClick={save}>
          {busy ? "…" : "Set alert"}
        </button>
      </div>
    </div>
  );
}

export function WidgetFocusModal({ widget, datasetId, dashboardId, onInsight, onClose }: {
  widget: Widget; datasetId?: string; dashboardId?: string | null; onInsight?: (id: string) => Promise<string>; onClose: () => void;
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 p-6" onClick={onClose}>
      <div className="w-full max-w-3xl" onClick={(e) => e.stopPropagation()}>
        <div className="mb-2 flex justify-end">
          <button onClick={onClose} className="rounded-lg bg-surface px-3 py-1 text-sm text-ink shadow-card hover:bg-canvas">Close ✕</button>
        </div>
        <WidgetCard widget={widget} datasetId={datasetId} dashboardId={dashboardId} onInsight={onInsight} big />
      </div>
    </div>
  );
}

function ForecastChart({ points }: { points: { label: string; value: number; projected: boolean }[] }) {
  const lastActual = points.map((p) => p.projected).lastIndexOf(false);
  const data = points.map((p, i) => ({
    label: p.label,
    actual: p.projected ? null : p.value,
    // connect the dashed projection to the last real point
    projected: p.projected || i === lastActual ? p.value : null,
  }));
  return (
    <ResponsiveContainer width="100%" height={190}>
      <LineChart data={data} margin={{ top: 8, right: 8, bottom: 4, left: -12 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
        <XAxis dataKey="label" tick={{ fontSize: 10, fill: "#64748b" }} />
        <YAxis tick={{ fontSize: 10, fill: "#64748b" }} />
        <Tooltip />
        <Line type="monotone" dataKey="actual" stroke="#0284c7" strokeWidth={2} dot={false} connectNulls />
        <Line type="monotone" dataKey="projected" stroke="#0284c7" strokeWidth={2}
          strokeDasharray="5 4" dot={{ r: 2 }} connectNulls />
      </LineChart>
    </ResponsiveContainer>
  );
}

function Note({ tone, children }: { tone: "why" | "insight"; children: React.ReactNode }) {
  const style = tone === "why"
    ? "border-sky-100 bg-sky-50/60 text-sky-900"
    : "border-teal-100 bg-teal-50/60 text-teal-900";
  return (
    <div className={`mx-4 mb-3 rounded-lg border px-3 py-2 text-xs leading-relaxed ${style}`}>
      <span className="font-semibold">{tone === "why" ? "Why this widget · " : "What it shows · "}</span>
      {children}
    </div>
  );
}

function renderBody(w: Widget, h: number | string = 200, fill = false) {
  if (w.chart_type === "decision") return <DecisionBody w={w} />;
  if (!w.rows?.length) return <p className="px-2 py-6 text-sm text-muted">No data.</p>;

  const x = w.encoding.x ?? w.columns[0];
  const y = w.encoding.y ?? w.columns[1] ?? w.columns[0];
  const axis = { fontSize: 11, fill: "#64748b" };

  switch (w.chart_type) {
    case "kpi": {
      const value = w.rows[0]?.[w.encoding.value ?? w.columns[0]];
      return (
        <div className={`flex flex-col items-start justify-center px-2 ${fill ? "h-full" : "py-5"}`}>
          <div className="text-3xl font-semibold tracking-tight text-ink">{fmt(value)}</div>
        </div>
      );
    }
    case "table":
      return <DataTable w={w} fill={fill} />;
    case "line":
    case "area":
      return (
        <Scrollable count={w.rows.length} height={h}>
          {w.chart_type === "area" ? (
            <AreaChart data={w.rows} margin={{ top: 8, right: 12, bottom: 4, left: -8 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#eef0f3" />
              <XAxis dataKey={x} tick={axis} tickLine={false} axisLine={false} interval="preserveStartEnd" minTickGap={16} />
              <YAxis tick={axis} tickLine={false} axisLine={false} width={44} />
              <Tooltip />
              <Area type="monotone" dataKey={y} stroke={COLORS[0]} fill={COLORS[0]} fillOpacity={0.15} strokeWidth={2} />
            </AreaChart>
          ) : (
            <LineChart data={w.rows} margin={{ top: 8, right: 12, bottom: 4, left: -8 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#eef0f3" />
              <XAxis dataKey={x} tick={axis} tickLine={false} axisLine={false} interval="preserveStartEnd" minTickGap={16} />
              <YAxis tick={axis} tickLine={false} axisLine={false} width={44} />
              <Tooltip />
              <Line type="monotone" dataKey={y} stroke={COLORS[0]} strokeWidth={2} dot={false} />
            </LineChart>
          )}
        </Scrollable>
      );
    case "pie":
    case "donut":
      return (
        <ResponsiveContainer width="100%" height={h}>
          <PieChart>
            <Tooltip />
            <Pie data={w.rows} dataKey={y} nameKey={x} outerRadius={80} innerRadius={w.chart_type === "donut" ? 52 : 0}>
              {w.rows.map((_, i) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}
            </Pie>
          </PieChart>
        </ResponsiveContainer>
      );
    case "scatter":
      return (
        <ResponsiveContainer width="100%" height={h}>
          <ScatterChart margin={{ top: 8, right: 12, bottom: 4, left: -8 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#eef0f3" />
            <XAxis dataKey={x} type="number" name={x} tick={axis} tickLine={false} axisLine={false} />
            <YAxis dataKey={y} type="number" name={y} tick={axis} tickLine={false} axisLine={false} width={44} />
            <Tooltip cursor={{ strokeDasharray: "3 3" }} />
            <Scatter data={w.rows} fill={COLORS[0]} />
          </ScatterChart>
        </ResponsiveContainer>
      );
    case "hbar":
      return (
        <ResponsiveContainer width="100%" height={h}>
          <BarChart data={w.rows} layout="vertical" margin={{ top: 8, right: 12, bottom: 4, left: 8 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#eef0f3" horizontal={false} />
            <XAxis type="number" tick={axis} tickLine={false} axisLine={false} />
            <YAxis dataKey={x} type="category" tick={axis} tickLine={false} axisLine={false} width={80} />
            <Tooltip cursor={{ fill: "#f1f5f9" }} />
            <Bar dataKey={y} radius={[0, 4, 4, 0]}>
              {w.rows.map((_, i) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      );
    default:
      return (
        <Scrollable count={w.rows.length} height={h}>
          <BarChart data={w.rows} margin={{ top: 8, right: 12, bottom: 4, left: -8 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#eef0f3" vertical={false} />
            <XAxis dataKey={x} tick={axis} tickLine={false} axisLine={false} interval="preserveStartEnd" minTickGap={8} />
            <YAxis tick={axis} tickLine={false} axisLine={false} width={44} />
            <Tooltip cursor={{ fill: "#f1f5f9" }} />
            <Bar dataKey={y} radius={[4, 4, 0, 0]}>
              {w.rows.map((_, i) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}
            </Bar>
          </BarChart>
        </Scrollable>
      );
  }
}

function Scrollable({ count, height, children }: {
  count: number; height: number | string; children: React.ReactElement;
}) {
  // widen past the container when there are many points, so long date ranges
  // scroll horizontally instead of cramming (or failing) into a fixed width
  const minWidth = count > 12 ? count * 46 : undefined;
  return (
    <div className="h-full overflow-x-auto">
      <div style={{ minWidth, height }}>
        <ResponsiveContainer width="100%" height="100%">{children}</ResponsiveContainer>
      </div>
    </div>
  );
}

function DecisionBody({ w }: { w: Widget }) {
  return (
    <div className="px-3 pb-2">
      <div className="rounded-lg border border-accent/20 bg-accent-soft/60 p-3">
        <p className="eyebrow text-accent-ink mb-1">Recommendation</p>
        <p className="text-sm leading-relaxed text-ink">{w.note ?? "No recommendation."}</p>
      </div>
      {w.rows?.length > 0 && (
        <div className="mt-2"><DataTable w={w} compact /></div>
      )}
    </div>
  );
}

function DataTable({ w, compact, fill }: { w: Widget; compact?: boolean; fill?: boolean }) {
  return (
    <div className={`px-2 overflow-auto ${compact ? "max-h-32" : fill ? "h-full" : "max-h-64"}`}>
      <table className="w-full text-sm">
        <thead className="text-left text-muted">
          <tr>{w.columns.map((c) => <th key={c} className="py-1 pr-3 font-medium">{c}</th>)}</tr>
        </thead>
        <tbody>
          {w.rows.map((r, i) => (
            <tr key={i} className="border-t border-line">
              {w.columns.map((c) => <td key={c} className="py-1 pr-3 font-mono text-xs">{fmt(r[c])}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
