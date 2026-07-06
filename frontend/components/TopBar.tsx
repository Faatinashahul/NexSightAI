"use client";

import type { DashboardSummary, Dataset } from "@/lib/types";
import type { DateRange } from "@/lib/dates";
import { DateRangeControl } from "./DateRangeControl";

interface Props {
  datasets: Dataset[];
  activeDatasetId: string | null;
  onSelectDataset: (id: string) => void;
  onOpenSettings: () => void;
  dashboards: DashboardSummary[];
  activeDashboardId: string | null;
  onOpenDashboard: (id: string) => void;
  onAssistant: () => void;
  onNewWorkspace: () => void;
  canCreate: boolean;
  dateRange: DateRange | null;
  onDateRange: (r: DateRange | null) => void;
  dataView: boolean;
  onData: () => void;
}

function label(d: Dataset) {
  if (d.kind === "group") return `${d.name} · ${d.member_count} files`;
  return d.row_count != null ? `${d.name} · ${d.row_count.toLocaleString()} rows` : d.name;
}

export function TopBar(props: Props) {
  const active = props.datasets.find((d) => d.id === props.activeDatasetId);
  return (
    <header className="shrink-0 border-b border-line bg-surface">
      <div className="flex items-center gap-4 px-5 h-14 bg-sky-900">
        <button className="flex items-center gap-2" onClick={props.onAssistant} title="Assistant home">
          <div className="grid h-7 w-7 place-items-center rounded-md bg-accent text-white text-xs font-bold">Nx</div>
          <span className="font-semibold tracking-tight text-white">NexSightAI</span>
        </button>

        <button onClick={props.onData} title="Choose in Data sources"
          className="ml-2 flex items-center gap-2 rounded-lg border border-line px-3 py-1.5 text-sm hover:border-accent/50">
          <span className={`h-2 w-2 rounded-full ${active ? "bg-emerald-500" : "bg-slate-300"}`} />
          <span className="font-medium text-ink max-w-[220px] truncate text-white">
            {active ? active.name : "Choose a dataset →"}
          </span>
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="text-muted"><path d="m6 9 6 6 6-6" /></svg>
        </button>

        <div className="ml-auto flex items-center gap-3">
          <span className="text-[11px] font-mono text-muted text-white">env: local</span>
          <button onClick={props.onData} title="Data sources"
            className={`flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium text-white ${
              props.dataView ? "bg-accent-soft text-accent-ink" : "text-muted hover:text-ink hover:bg-line/60"}`}>
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <ellipse cx="12" cy="5" rx="8" ry="3" /><path d="M4 5v6c0 1.7 3.6 3 8 3s8-1.3 8-3V5" />
              <path d="M4 11v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6" /></svg>
            Data sources
          </button>
          <button onClick={props.onOpenSettings} title="Settings"
            className="grid h-9 w-9 place-items-center text-white rounded-lg text-muted hover:text-ink hover:bg-line/60">
            <Gear />
          </button>
        </div>
      </div>

      <nav className="flex items-center gap-1 px-4 h-11 border-t border-line overflow-x-auto">
        <Tab active={props.activeDashboardId === null && !props.dataView} onClick={props.onAssistant}>AI Assistant</Tab>
        {props.dashboards.map((d) => (
          <Tab key={d.dashboard_id} active={d.dashboard_id === props.activeDashboardId && !props.dataView}
            onClick={() => props.onOpenDashboard(d.dashboard_id)}>{d.title}</Tab>
        ))}
        <button onClick={props.onNewWorkspace} disabled={!props.canCreate}
          className="ml-1 grid h-7 w-7 place-items-center rounded-lg text-muted hover:text-accent
                     hover:bg-accent-soft disabled:opacity-40 disabled:cursor-not-allowed"
          title="New workspace">+</button>
        <div className="ml-auto pr-1"><DateRangeControl range={props.dateRange} onChange={props.onDateRange} /></div>
      </nav>
    </header>
  );
}

function Tab({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button onClick={onClick}
      className={`rounded-lg px-3 py-1.5 text-sm whitespace-nowrap transition-colors ${
        active ? "bg-accent-soft text-accent-ink font-medium" : "text-muted hover:text-ink hover:bg-line/50"}`}>
      {children}
    </button>
  );
}

function Gear() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="12" cy="12" r="3" />
      <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
    </svg>
  );
}
