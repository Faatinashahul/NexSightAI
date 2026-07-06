"use client";

import { useMemo, useState } from "react";
import type { CatalogEntry, ChartType, WidgetRequest } from "@/lib/types";

type Mode = "custom" | "ai" | "decision";

interface Props {
  catalog: CatalogEntry[];
  measures: string[];
  dimensions: string[];
  timeColumns: string[];
  members: { table: string; name: string }[];
  busy: boolean;
  onAddCustom: (req: WidgetRequest) => void;
  onAddAi: (request: string) => void;
  onAddDecision: (goal: string) => void;
  onClose: () => void;
}

export function WidgetBuilderModal(props: Props) {
  const [mode, setMode] = useState<Mode>("custom");
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/30 p-4" onClick={props.onClose}>
      <div className="card w-full max-w-lg p-5 max-h-[88vh] overflow-auto" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold">Add widget</h2>
          <button className="text-muted hover:text-ink" onClick={props.onClose}>×</button>
        </div>

        <div className="mt-4 flex gap-1 rounded-lg bg-canvas p-1">
          {(["custom", "ai", "decision"] as Mode[]).map((m) => (
            <button key={m} onClick={() => setMode(m)}
              className={`flex-1 rounded-md px-3 py-1.5 text-sm capitalize transition-colors ${
                mode === m ? "bg-surface shadow-card text-ink font-medium" : "text-muted hover:text-ink"}`}>
              {m === "ai" ? "AI" : m}
            </button>
          ))}
        </div>

        {mode === "custom" && <CustomForm {...props} />}
        {mode === "ai" && <PromptForm busy={props.busy} onSubmit={props.onAddAi}
          label="Generate widget" placeholder='e.g. "average repair cost by ward" — joins across files in a group' />}
        {mode === "decision" && <PromptForm busy={props.busy} onSubmit={props.onAddDecision}
          label="Build decision widget" placeholder='e.g. "which ward should get the next repair budget?"'
          hint="The assistant gathers the relevant data and recommends an action." />}
      </div>
    </div>
  );
}

function PromptForm({ busy, onSubmit, label, placeholder, hint }: {
  busy: boolean; onSubmit: (s: string) => void; label: string; placeholder: string; hint?: string;
}) {
  const [text, setText] = useState("");
  return (
    <div className="mt-4">
      <p className="eyebrow mb-1.5">Describe what you want</p>
      <textarea rows={3} value={text} onChange={(e) => setText(e.target.value)} autoFocus placeholder={placeholder}
        className="w-full resize-none rounded-lg border border-line px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-accent/30" />
      {hint && <p className="mt-2 text-xs text-muted">{hint}</p>}
      <Actions busy={busy} disabled={!text.trim()} onSubmit={() => onSubmit(text.trim())} label={label} />
    </div>
  );
}

function CustomForm({ catalog, measures, dimensions, timeColumns, members, busy, onAddCustom }: Props) {
  const [type, setType] = useState<ChartType>("bar");
  const [pickedM, setPickedM] = useState<string[]>([]);
  const [pickedD, setPickedD] = useState<string[]>([]);
  const [timeCol, setTimeCol] = useState<string>(timeColumns[0] ?? "");
  const [grain, setGrain] = useState("month");
  const [title, setTitle] = useState("");
  const [table, setTable] = useState<string>(members[0]?.table ?? "");

  const entry = useMemo(() => catalog.find((c) => c.type === type), [catalog, type]);
  const choices = catalog.filter((c) => c.type !== "decision");

  function toggle(list: string[], set: (v: string[]) => void, value: string, max: number) {
    if (list.includes(value)) set(list.filter((v) => v !== value));
    else if (max === 1) set([value]);
    else if (list.length < max) set([...list, value]);
  }

  const valid = entry
    ? pickedM.length >= entry.measures.min && pickedM.length <= entry.measures.max &&
      pickedD.length >= entry.dimensions.min && pickedD.length <= entry.dimensions.max &&
      (!entry.needs_time || !!timeCol)
    : false;

  return (
    <div>
      {members.length > 1 && (
        <>
          <p className="eyebrow mt-4 mb-1.5">File</p>
          <select className="w-full rounded-lg border border-line px-2.5 py-1.5 text-sm"
            value={table} onChange={(e) => setTable(e.target.value)}>
            {members.map((m) => <option key={m.table} value={m.table}>{m.name}</option>)}
          </select>
          <p className="mt-1 text-xs text-muted">Custom widgets target one file. Use the AI tab to join across files.</p>
        </>
      )}

      <p className="eyebrow mt-4 mb-1.5">Chart type</p>
      <div className="grid grid-cols-3 gap-2">
        {choices.map((c) => (
          <button key={c.type} title={c.description}
            onClick={() => { setType(c.type); setPickedM([]); setPickedD([]); }}
            className={`rounded-lg border px-2 py-2 text-sm transition-colors ${
              type === c.type ? "border-accent bg-accent-soft text-accent-ink font-medium"
                              : "border-line text-muted hover:text-ink hover:border-accent/40"}`}>
            {c.label}
          </button>
        ))}
      </div>

      {entry && entry.measures.max > 0 && (
        <Picker label={entry.measures.max === 1 ? "Measure" : `Measures (up to ${entry.measures.max})`}
          options={measures} picked={pickedM}
          onToggle={(v) => toggle(pickedM, setPickedM, v, entry.measures.max)} empty="No measures detected." />
      )}
      {entry && entry.dimensions.max > 0 && (
        <Picker label={entry.dimensions.max === 1 ? "Dimension" : `Dimensions (up to ${entry.dimensions.max})`}
          options={dimensions} picked={pickedD}
          onToggle={(v) => toggle(pickedD, setPickedD, v, entry.dimensions.max)} empty="No dimensions detected." />
      )}
      {entry?.needs_time && (
        <div className="mt-4 flex gap-2">
          <div className="flex-1">
            <p className="eyebrow mb-1.5">Time column</p>
            <select className="w-full rounded-lg border border-line px-2.5 py-1.5 text-sm"
              value={timeCol} onChange={(e) => setTimeCol(e.target.value)}>
              <option value="" disabled>Select…</option>
              {timeColumns.map((t) => <option key={t} value={t}>{t}</option>)}
            </select>
          </div>
          <div className="w-32">
            <p className="eyebrow mb-1.5">Grain</p>
            <select className="w-full rounded-lg border border-line px-2.5 py-1.5 text-sm"
              value={grain} onChange={(e) => setGrain(e.target.value)}>
              {["day", "week", "month", "quarter", "year"].map((g) => <option key={g}>{g}</option>)}
            </select>
          </div>
        </div>
      )}

      <p className="eyebrow mt-4 mb-1.5">Title (optional)</p>
      <input className="w-full rounded-lg border border-line px-3 py-2 text-sm"
        placeholder="Auto-generated if left blank" value={title} onChange={(e) => setTitle(e.target.value)} />

      <Actions busy={busy} disabled={!valid} label="Add widget" onSubmit={() => onAddCustom({
        chart_type: type, title: title.trim() || undefined, table: table || null,
        measures: pickedM, dimensions: pickedD,
        time_column: entry?.needs_time ? timeCol : null, time_grain: grain, limit: 20,
      })} />
    </div>
  );
}

function Actions({ busy, disabled, onSubmit, label }: {
  busy: boolean; disabled: boolean; onSubmit: () => void; label: string;
}) {
  return (
    <div className="mt-5 flex justify-end">
      <button className="btn-primary" disabled={busy || disabled} onClick={onSubmit}>
        {busy ? "Adding…" : label}
      </button>
    </div>
  );
}

function Picker({ label, options, picked, onToggle, empty }: {
  label: string; options: string[]; picked: string[]; onToggle: (v: string) => void; empty: string;
}) {
  return (
    <div className="mt-4">
      <p className="eyebrow mb-1.5">{label}</p>
      {options.length === 0 ? <p className="text-xs text-muted">{empty}</p> : (
        <div className="flex flex-wrap gap-1.5">
          {options.map((o) => (
            <button key={o} onClick={() => onToggle(o)}
              className={`rounded-full border px-2.5 py-1 text-xs font-mono transition-colors ${
                picked.includes(o) ? "border-accent bg-accent text-white" : "border-line text-ink hover:border-accent/40"}`}>
              {o}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
