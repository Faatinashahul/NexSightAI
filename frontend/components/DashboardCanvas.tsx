"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import GridLayout, { WidthProvider, type Layout } from "react-grid-layout";
import type { RenderedDashboard, Widget } from "@/lib/types";
import { api } from "@/lib/api";
import { WidgetCard, WidgetFocusModal } from "./Widget";
import "react-grid-layout/css/styles.css";
import "react-resizable/css/styles.css";

// WidthProvider watches its own container (including when a sibling panel like
// the right sidebar collapses/expands) and re-measures automatically — more
// robust than a hand-rolled ResizeObserver, and it's react-grid-layout's own
// documented way to make the grid track its parent's width live.
const AutoGridLayout = WidthProvider(GridLayout);

interface Props {
  dashboard: RenderedDashboard | null;
  loading: boolean;
  hasSource: boolean;
  canAddWidget: boolean;
  onAddWidget: () => void;
  onRemoveWidget: (id: string) => void;
  onRename: (title: string) => void;
  onDelete?: (id: string) => void;
  onInsight: (widgetId: string) => Promise<string>;
}

const COLS = 12;
const ROW_H = 34; // px per grid row unit

export function DashboardCanvas(props: Props) {
  const [focused, setFocused] = useState<Widget | null>(null);
  const { dashboard, loading, hasSource } = props;
  const saveTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const layout: Layout[] = useMemo(() => {
    if (!dashboard) return [];
    return dashboard.widgets.map((w, i) => ({
      i: w.id,
      x: w.grid?.x ?? (i * 4) % COLS,
      y: w.grid?.y ?? Math.floor((i * 4) / COLS) * 4,
      w: w.grid?.w ?? (w.chart_type === "kpi" ? 3 : 6),
      h: w.grid?.h ?? (w.chart_type === "kpi" ? 3 : 8),
      minW: 2, minH: w.chart_type === "kpi" ? 2 : 4,
    }));
  }, [dashboard]);

  function onLayoutChange(next: Layout[]) {
    if (!dashboard) return;
    if (saveTimer.current) clearTimeout(saveTimer.current);
    saveTimer.current = setTimeout(() => {
      api.updateLayout(dashboard.dashboard_id,
        next.map((l) => ({ id: l.i, x: l.x, y: l.y, w: l.w, h: l.h })))
        .catch(() => { /* best-effort — local layout still reflects the move */ });
    }, 500);
  }

  if (loading) return <Center>Running queries…</Center>;

  if (!dashboard) {
    return (
      <Center>
        <div className="max-w-sm text-center">
          <h2 className="text-lg font-semibold text-ink">No workspace open</h2>
          <p className="mt-1 text-sm text-muted">
            {hasSource
              ? "Ask the assistant to build a dashboard, start a new workspace, or open a saved one."
              : "Upload a CSV or Excel file to get started, then run understanding on it."}
          </p>
        </div>
      </Center>
    );
  }

  return (
    <div className="flex-1 overflow-y-auto">
      <div className="flex items-end justify-between gap-4 px-6 pt-5 pb-2">
        <div className="min-w-0">
          <p className="eyebrow">{dashboard.domain ?? "workspace"}</p>
          <EditableTitle title={dashboard.title} onRename={props.onRename} />
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <span className="hidden sm:inline text-xs text-muted">drag a header to move · drag a corner to resize</span>
          <button className="btn-primary" onClick={props.onAddWidget} disabled={!props.canAddWidget}>
            + Add widget
          </button>
          {props.onDelete && (
            <button title="Delete workspace" onClick={() => props.onDelete!(dashboard.dashboard_id)}
              className="rounded-lg border border-line px-3 py-2 text-sm text-muted hover:border-rose-300 hover:text-rose-600">
              Delete
            </button>
          )}
        </div>
      </div>

      {dashboard.widgets.length === 0 ? (
        <Center>
          <div className="text-center">
            <p className="text-sm text-muted">This workspace is empty.</p>
            <button className="btn-primary mt-3" onClick={props.onAddWidget} disabled={!props.canAddWidget}>
              + Add your first widget
            </button>
          </div>
        </Center>
      ) : (
        <div className="px-6 pb-8 pt-1">
          <AutoGridLayout
            className="layout" layout={layout} cols={COLS} rowHeight={ROW_H}
            margin={[14, 14]} draggableHandle=".widget-drag-handle"
            onDragStop={(l) => onLayoutChange(l)} onResizeStop={(l) => onLayoutChange(l)}
            compactType="vertical" preventCollision={false}
          >
            {dashboard.widgets.map((w) => (
              <div key={w.id}>
                <WidgetCard widget={w} datasetId={dashboard.data_source_id ?? undefined} dashboardId={dashboard.dashboard_id}
                  onExpand={() => setFocused(w)} onRemove={props.onRemoveWidget}
                  onInsight={props.onInsight} fillHeight dragHandle />
              </div>
            ))}
          </AutoGridLayout>
        </div>
      )}
      {focused && (
        <WidgetFocusModal widget={focused} datasetId={dashboard.data_source_id ?? undefined} dashboardId={dashboard.dashboard_id}
          onInsight={props.onInsight} onClose={() => setFocused(null)} />
      )}
    </div>
  );
}

function EditableTitle({ title, onRename }: { title: string; onRename: (t: string) => void }) {
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState(title);
  useEffect(() => setValue(title), [title]);

  function commit() {
    setEditing(false);
    const t = value.trim();
    if (t && t !== title) onRename(t);
    else setValue(title);
  }

  if (editing) {
    return (
      <input
        autoFocus value={value} onChange={(e) => setValue(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => { if (e.key === "Enter") commit(); if (e.key === "Escape") { setValue(title); setEditing(false); } }}
        className="text-xl font-semibold tracking-tight text-ink bg-transparent border-b border-accent/50 focus:outline-none"
      />
    );
  }
  return (
    <h1 className="group flex items-center gap-2 text-xl font-semibold tracking-tight text-ink cursor-text truncate"
        onClick={() => setEditing(true)} title="Click to rename">
      {title}
      <span className="text-xs text-muted opacity-0 group-hover:opacity-100">edit</span>
    </h1>
  );
}

function Center({ children }: { children: React.ReactNode }) {
  return <div className="flex flex-1 items-center justify-center text-muted">{children}</div>;
}
