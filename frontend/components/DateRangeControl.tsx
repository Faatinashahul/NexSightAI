"use client";

import { useState } from "react";
import { PRESETS, resolvePreset, type DateRange, type PresetId } from "@/lib/dates";

interface Props {
  range: DateRange | null;
  onChange: (range: DateRange | null) => void;
}

export function DateRangeControl({ range, onChange }: Props) {
  const [preset, setPreset] = useState<PresetId>("all");
  const [open, setOpen] = useState(false);

  function pick(id: PresetId) {
    setPreset(id);
    if (id === "custom") { setOpen(true); onChange({ start: range?.start ?? null, end: range?.end ?? null }); }
    else { setOpen(false); onChange(resolvePreset(id)); }
  }

  return (
    <div className="flex items-center gap-2">
      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
        className="text-muted"><rect x="3" y="4" width="18" height="18" rx="2" /><path d="M16 2v4M8 2v4M3 10h18" /></svg>
      <select value={preset} onChange={(e) => pick(e.target.value as PresetId)}
        className="rounded-lg border border-line bg-surface px-2.5 py-1.5 text-xs font-medium text-ink
                   focus:outline-none focus:ring-2 focus:ring-accent/30">
        {PRESETS.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
      </select>

      {(preset === "custom" || open) && (
        <div className="flex items-center gap-1">
          <input type="date" value={range?.start ?? ""}
            onChange={(e) => onChange({ start: e.target.value || null, end: range?.end ?? null })}
            className="rounded-lg border border-line px-2 py-1 text-xs" />
          <span className="text-muted text-xs">→</span>
          <input type="date" value={range?.end ?? ""}
            onChange={(e) => onChange({ start: range?.start ?? null, end: e.target.value || null })}
            className="rounded-lg border border-line px-2 py-1 text-xs" />
        </div>
      )}
    </div>
  );
}
