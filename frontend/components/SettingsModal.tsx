"use client";

import { useState } from "react";
import type { Dataset } from "@/lib/types";

const MAX_MB = 200;

interface Props {
  datasets: Dataset[];
  uploading: boolean;
  creatingGroup: boolean;
  onUpload: (files: File[]) => Promise<{ id: string; name: string }[]>;
  onCreateDataset: (name: string, memberIds: string[]) => void;
  onIngestUrl: (name: string, url: string) => void;
  onRegisterCloud: (name: string, uri: string, format: string) => void;
  onClose: () => void;
}

type Tab = "upload" | "url" | "cloud" | "combine";

const TABS: { id: Tab; label: string }[] = [
  { id: "upload", label: "Upload files" },
  { id: "url", label: "From URL / API" },
  { id: "cloud", label: "Large file" },
  { id: "combine", label: "Combine" },
];

export function SettingsModal(props: Props) {
  const [tab, setTab] = useState<Tab>("upload");
  const sources = props.datasets.filter((d) => d.kind === "source");

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/30 p-4" onClick={props.onClose}>
      <div className="card w-full max-w-xl p-5 max-h-[88vh] overflow-auto" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold">Add data</h2>
          <button className="text-muted hover:text-ink" onClick={props.onClose}>×</button>
        </div>
        <p className="mt-1 text-xs text-muted">Bring data in from a file, a live URL/API, or Cloud Storage — it loads into BigQuery and becomes a dataset.</p>

        <div className="mt-4 flex gap-1 rounded-lg bg-canvas p-1">
          {TABS.map((t) => (
            <button key={t.id} onClick={() => setTab(t.id)}
              className={`flex-1 rounded-md px-2 py-1.5 text-xs transition-colors ${
                tab === t.id ? "bg-surface shadow-card text-ink font-medium" : "text-muted hover:text-ink"}`}>
              {t.label}
            </button>
          ))}
        </div>

        {tab === "upload" && <UploadTab {...props} sources={sources} />}
        {tab === "url" && <UrlTab busy={props.creatingGroup} onIngest={props.onIngestUrl} />}
        {tab === "cloud" && <CloudTab busy={props.creatingGroup} onRegister={props.onRegisterCloud} />}
        {tab === "combine" && <CombineTab sources={sources} busy={props.creatingGroup} onCreate={props.onCreateDataset} />}
      </div>
    </div>
  );
}

function UploadTab({ sources, uploading, creatingGroup, onUpload, onCreateDataset }: Props & { sources: Dataset[] }) {
  const [picked, setPicked] = useState<File[]>([]);
  const [uploaded, setUploaded] = useState<{ id: string; name: string }[] | null>(null);
  const [name, setName] = useState("");
  const tooBig = picked.find((f) => f.size > MAX_MB * 1024 * 1024);

  async function doUpload() {
    const result = await onUpload(picked);
    if (result.length > 0) { setUploaded(result); setName(result.length === 1 ? result[0].name : "New dataset"); setPicked([]); }
  }

  if (uploaded) {
    return (
      <NameStep title="Name this dataset" files={uploaded.map((u) => u.name)} name={name} setName={setName}
        busy={creatingGroup} onCreate={() => onCreateDataset(name.trim(), uploaded.map((u) => u.id))} />
    );
  }

  return (
    <div className="mt-4">
      <label className="block cursor-pointer rounded-xl border-2 border-dashed border-line p-6 text-center hover:border-accent/50">
        <input type="file" multiple accept=".csv,.tsv,.txt,.json,.ndjson,.parquet,.pq,.xlsx,.xls,.xlsm" hidden
          onChange={(e) => setPicked(Array.from(e.target.files ?? []))} />
        <p className="text-sm font-medium text-ink">Click to choose files</p>
        <p className="mt-1 text-xs text-muted">CSV, TSV, JSON (nested ok), Parquet, Excel · up to {MAX_MB} MB each</p>
      </label>

      {tooBig && (
        <p className="mt-2 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">
          “{tooBig.name}” is over {MAX_MB} MB. Use the <b>Large file</b> tab to load it from Cloud Storage instead.
        </p>
      )}

      {picked.length > 0 && !tooBig && (
        <div className="mt-3 space-y-1">
          {picked.map((f, i) => (
            <div key={i} className="flex items-center justify-between rounded-lg border border-line px-3 py-1.5 text-sm">
              <span className="truncate">{f.name}</span>
              <span className="text-xs text-muted">{(f.size / 1e6).toFixed(1)} MB</span>
            </div>
          ))}
          <button className="btn-primary mt-2 w-full" disabled={uploading} onClick={doUpload}>
            {uploading ? "Uploading…" : `Upload ${picked.length} file${picked.length === 1 ? "" : "s"}`}
          </button>
        </div>
      )}

      <SourceList sources={sources} />
    </div>
  );
}

function UrlTab({ busy, onIngest }: { busy: boolean; onIngest: (name: string, url: string) => void }) {
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  return (
    <div className="mt-4 space-y-3">
      <p className="text-sm text-muted">Pull data straight from a live URL or API endpoint (CSV or JSON). It loads into BigQuery now, and you can refresh it later to pick up new data.</p>
      <Field label="Dataset name" value={name} set={setName} placeholder="e.g. NYC 311 live" />
      <Field label="URL" value={url} set={setUrl} placeholder="https://data.cityofnewyork.us/resource/…​.json" mono />
      <button className="btn-primary w-full" disabled={busy || !name.trim() || !url.trim()}
        onClick={() => onIngest(name.trim(), url.trim())}>
        {busy ? "Fetching & loading…" : "Fetch & load"}
      </button>
    </div>
  );
}

function CloudTab({ busy, onRegister }: { busy: boolean; onRegister: (name: string, uri: string, format: string) => void }) {
  const [name, setName] = useState("");
  const [uri, setUri] = useState("");
  const [format, setFormat] = useState("csv");
  return (
    <div className="mt-4 space-y-3">
      <p className="text-sm text-muted">For large files (GB-scale). Upload the file to Cloud Storage, then register its path here — BigQuery loads it server-side with no size limit, and it appears as a dataset.</p>
      <pre className="rounded-lg bg-ink/95 p-3 text-[11px] leading-relaxed text-slate-100 font-mono overflow-auto">gcloud storage cp big.csv gs://your-bucket/raw/big.csv</pre>
      <Field label="Dataset name" value={name} set={setName} placeholder="e.g. 311 service requests" />
      <Field label="Cloud Storage path" value={uri} set={setUri} placeholder="gs://your-bucket/raw/big.csv" mono />
      <div>
        <p className="eyebrow mb-1.5">Format</p>
        <div className="flex gap-1 rounded-lg bg-canvas p-1 w-40">
          {["csv", "parquet"].map((f) => (
            <button key={f} onClick={() => setFormat(f)}
              className={`flex-1 rounded-md px-2 py-1 text-xs ${format === f ? "bg-surface shadow-card font-medium" : "text-muted"}`}>{f}</button>
          ))}
        </div>
      </div>
      <button className="btn-primary w-full" disabled={busy || !name.trim() || !uri.startsWith("gs://")}
        onClick={() => onRegister(name.trim(), uri.trim(), format)}>
        {busy ? "Loading into BigQuery…" : "Register & load"}
      </button>
    </div>
  );
}

function CombineTab({ sources, busy, onCreate }: { sources: Dataset[]; busy: boolean; onCreate: (name: string, ids: string[]) => void }) {
  const [name, setName] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const toggle = (id: string) => setPicked((p) => p.includes(id) ? p.filter((x) => x !== id) : [...p, id]);
  return (
    <div className="mt-4">
      <p className="text-sm text-muted">Bundle several loaded files into one dataset so the assistant can join across them.</p>
      <Field label="Dataset name" value={name} set={setName} placeholder="e.g. City operations" />
      <p className="eyebrow mt-4 mb-1.5">Pick files</p>
      {sources.length === 0 ? <p className="text-xs text-muted">Load some files first.</p> : (
        <div className="space-y-1.5 max-h-48 overflow-auto">
          {sources.map((s) => (
            <label key={s.id} className="flex items-center gap-2 rounded-lg border border-line px-3 py-2 cursor-pointer hover:border-accent/40">
              <input type="checkbox" checked={picked.includes(s.id)} onChange={() => toggle(s.id)} />
              <span className="text-sm text-ink">{s.name}</span>
            </label>
          ))}
        </div>
      )}
      <button className="btn-primary mt-4 w-full" disabled={busy || picked.length < 1 || !name.trim()}
        onClick={() => onCreate(name.trim(), picked)}>
        {busy ? "Creating…" : "Create dataset"}
      </button>
    </div>
  );
}

function NameStep({ title, files, name, setName, busy, onCreate }: {
  title: string; files: string[]; name: string; setName: (s: string) => void; busy: boolean; onCreate: () => void;
}) {
  return (
    <div className="mt-4">
      <p className="text-sm font-medium text-ink">{title}</p>
      <ul className="mt-2 space-y-1">
        {files.map((f, i) => <li key={i} className="rounded-lg border border-line px-3 py-1.5 text-sm">{f}</li>)}
      </ul>
      <Field label="Dataset name" value={name} set={setName} autoFocus />
      <button className="btn-primary mt-4 w-full" disabled={busy || !name.trim()} onClick={onCreate}>
        {busy ? "Creating…" : "Create dataset"}
      </button>
    </div>
  );
}

function SourceList({ sources }: { sources: Dataset[] }) {
  return (
    <>
      <p className="eyebrow mt-5 mb-2">Loaded files</p>
      {sources.length === 0 ? <p className="text-xs text-muted">Nothing loaded yet.</p> : (
        <ul className="space-y-1">
          {sources.map((s) => (
            <li key={s.id} className="flex items-center justify-between rounded-lg border border-line px-3 py-1.5 text-sm">
              <span className="truncate">{s.name}</span>
              {s.row_count != null && <span className="text-xs text-muted">{s.row_count.toLocaleString()} rows</span>}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

function Field({ label, value, set, placeholder, mono, autoFocus }: {
  label: string; value: string; set: (s: string) => void; placeholder?: string; mono?: boolean; autoFocus?: boolean;
}) {
  return (
    <div>
      <p className="eyebrow mb-1.5">{label}</p>
      <input className={`w-full rounded-lg border border-line px-3 py-2 text-sm ${mono ? "font-mono text-xs" : ""}`}
        value={value} placeholder={placeholder} autoFocus={autoFocus} onChange={(e) => set(e.target.value)} />
    </div>
  );
}
