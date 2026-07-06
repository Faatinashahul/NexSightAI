"use client";

import { useState } from "react";
import type { Dataset } from "@/lib/types";

interface Props {
  datasets: Dataset[];
  onAdd: () => void;
  onUse: (id: string) => void;
  onRefresh: (id: string) => Promise<void>;
  onDelete: (id: string, name: string) => Promise<void>;
}

function isLive(d: Dataset) {
  return d.origin === "url" || d.origin === "cloud" || d.origin === "live";
}

export function DataSourcesView({ datasets, onAdd, onUse, onRefresh, onDelete }: Props) {
  const [refreshing, setRefreshing] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);
  const groups = datasets.filter((d) => d.kind === "group");
  const sources = datasets.filter((d) => d.kind === "source");

  async function refresh(id: string) {
    setRefreshing(id);
    try { await onRefresh(id); } finally { setRefreshing(null); }
  }
  async function remove(id: string, name: string) {
    if (!confirm(`Delete “${name}”? This can't be undone.`)) return;
    setDeleting(id);
    try { await onDelete(id, name); } finally { setDeleting(null); }
  }
  const DeleteBtn = ({ id, name }: { id: string; name: string }) => (
    <button title="Delete" disabled={deleting === id} onClick={() => remove(id, name)}
      className="rounded-lg border border-line px-2 py-1 text-xs text-muted hover:border-rose-300 hover:text-rose-600 disabled:opacity-50">
      {deleting === id ? "…" : "Delete"}
    </button>
  );

  return (
    <div className="flex-1 overflow-y-auto bg-canvas">
      <div className="mx-auto max-w-4xl px-6 py-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-ink">Data sources</h1>
            <p className="mt-1 text-sm text-muted">Everything loaded into BigQuery — files, live URLs, and cloud data.</p>
          </div>
          <button className="btn-primary" onClick={onAdd}>+ Add data</button>
        </div>

        <Section title="Datasets" hint="What you query and build on">
          {groups.length === 0 ? <Empty>No datasets yet. Add data, then combine files into a dataset.</Empty> : (
            <Table>
              {groups.map((d) => (
                <Row key={d.id} name={d.name} badge="dataset" live={isLive(d)}
                  meta={`${d.member_count ?? 0} file${d.member_count === 1 ? "" : "s"}`}>
                  <button className="rounded-lg border border-line px-2.5 py-1 text-xs font-medium text-ink hover:border-accent/50 hover:text-accent" onClick={() => onUse(d.id)}>Use</button>
                  <DeleteBtn id={d.id} name={d.name} />
                </Row>
              ))}
            </Table>
          )}
        </Section>

        <Section title="Loaded files" hint="Raw sources — group them into a dataset to query">
          {sources.length === 0 ? <Empty>Nothing loaded yet.</Empty> : (
            <Table>
              {sources.map((d) => (
                <Row key={d.id} name={d.name} badge={d.origin === "url" ? "live url" : d.origin === "cloud" ? "cloud" : "file"}
                  live={isLive(d)} meta={d.row_count != null ? `${d.row_count.toLocaleString()} rows` : "—"}>
                  {isLive(d) && (
                    <button className="rounded-lg border border-line px-2.5 py-1 text-xs font-medium text-ink hover:border-accent/50 hover:text-accent" disabled={refreshing === d.id} onClick={() => refresh(d.id)}>
                      {refreshing === d.id ? "Refreshing…" : "↻ Refresh"}
                    </button>
                  )}
                  <DeleteBtn id={d.id} name={d.name} />
                </Row>
              ))}
            </Table>
          )}
        </Section>
      </div>
    </div>
  );
}

function Section({ title, hint, children }: { title: string; hint: string; children: React.ReactNode }) {
  return (
    <div className="mt-7">
      <div className="mb-2">
        <p className="text-sm font-semibold text-ink">{title}</p>
        <p className="text-xs text-muted">{hint}</p>
      </div>
      {children}
    </div>
  );
}

function Table({ children }: { children: React.ReactNode }) {
  return <div className="overflow-hidden rounded-xl border border-line divide-y divide-line">{children}</div>;
}

function Row({ name, badge, live, meta, children }: {
  name: string; badge: string; live: boolean; meta: string; children?: React.ReactNode;
}) {
  return (
    <div className="flex items-center gap-3 bg-surface px-4 py-3">
      <span className={`h-2 w-2 shrink-0 rounded-full ${live ? "bg-emerald-500" : "bg-slate-300"}`}
        title={live ? "live" : "stored"} />
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-medium text-ink">{name}</p>
        <p className="text-xs text-muted">{badge} · {live ? "live" : "stored"}</p>
      </div>
      <span className="text-xs text-muted">{meta}</span>
      <div className="flex items-center gap-2">{children}</div>
    </div>
  );
}

function Empty({ children }: { children: React.ReactNode }) {
  return <p className="rounded-xl border border-dashed border-line px-4 py-6 text-center text-xs text-muted">{children}</p>;
}
