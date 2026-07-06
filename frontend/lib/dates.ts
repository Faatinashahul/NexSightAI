// Global date-range presets. Each resolves to concrete {start, end} ISO dates
// (or null for "all time"), which the backend injects as a WHERE on the time column.
export interface DateRange {
  start: string | null;
  end: string | null;
}

export type PresetId =
  | "all" | "30d" | "90d" | "6m" | "12m" | "ytd" | "prev" | "custom";

export const PRESETS: { id: PresetId; label: string }[] = [
  { id: "all", label: "All time" },
  { id: "30d", label: "Last 30 days" },
  { id: "90d", label: "Last 90 days" },
  { id: "6m", label: "Last 6 months" },
  { id: "12m", label: "Last 12 months" },
  { id: "ytd", label: "Year to date" },
  { id: "prev", label: "Previous 6 months" },
  { id: "custom", label: "Custom range…" },
];

const iso = (d: Date) => d.toISOString().slice(0, 10);

function shift(months: number): Date {
  const d = new Date();
  d.setMonth(d.getMonth() + months);
  return d;
}

export function resolvePreset(id: PresetId): DateRange | null {
  const today = iso(new Date());
  switch (id) {
    case "all": return null;
    case "30d": { const d = new Date(); d.setDate(d.getDate() - 30); return { start: iso(d), end: today }; }
    case "90d": { const d = new Date(); d.setDate(d.getDate() - 90); return { start: iso(d), end: today }; }
    case "6m": return { start: iso(shift(-6)), end: today };
    case "12m": return { start: iso(shift(-12)), end: today };
    case "ytd": return { start: `${new Date().getFullYear()}-01-01`, end: today };
    case "prev": return { start: iso(shift(-12)), end: iso(shift(-6)) };
    case "custom": return { start: null, end: null };
  }
}
