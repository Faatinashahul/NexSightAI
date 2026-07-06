"use client";

import { useState } from "react";
import type { AskEntry } from "@/lib/chats";

interface Props {
  entries: AskEntry[];
  busy: boolean;
  disabled: boolean;
  disabledReason: string;
  onAsk: (q: string) => void;
}

const PROMPTS = [
  "What are the top values and how do they compare?",
  "Show the trend over time",
  "Which category contributes the most?",
];

export function AssistantView({ entries, busy, disabled, disabledReason, onAsk }: Props) {
  const [text, setText] = useState("");
  function submit() {
    const t = text.trim();
    if (!t || busy || disabled) return;
    onAsk(t); setText("");
  }

  return (
    <div className="flex flex-1 flex-col">
      <div className="flex-1 overflow-y-auto px-6 py-6">
        {entries.length === 0 ? (
          <div className="mx-auto max-w-xl pt-10 text-center">
            <h1 className="text-2xl font-semibold tracking-tight text-ink">Ask anything about your data</h1>
            <p className="mt-2 text-sm text-muted">
              The assistant reads the rows and columns, analyzes them, and answers — sending a
              chart to the sidebar when it helps.
            </p>
            {!disabled && (
              <div className="mt-6 flex flex-col items-stretch gap-2">
                {PROMPTS.map((p) => (
                  <button key={p} onClick={() => onAsk(p)}
                    className="rounded-lg border border-line px-3 py-2 text-sm text-ink hover:border-accent/40 hover:bg-accent-soft/40 transition-colors">
                    {p}
                  </button>
                ))}
              </div>
            )}
          </div>
        ) : (
          <div className="mx-auto max-w-2xl space-y-5">
            {entries.map((e, i) => (
              <div key={i} className="space-y-2">
                <p className="text-sm font-medium text-ink">{e.question}</p>
                <div className="card p-4">
                  <p className="text-sm leading-relaxed text-ink">{e.answer.answer}</p>
                  {e.answer.rows.length > 0 && <MiniTable columns={e.answer.columns} rows={e.answer.rows} />}
                  {e.answer.chart && <p className="mt-2 text-xs text-teal-700">↗ chart added to the sidebar</p>}
                </div>
              </div>
            ))}
            {busy && <p className="text-sm text-muted">Thinking…</p>}
          </div>
        )}
      </div>

      <div className="border-t border-line bg-surface p-4">
        <div className="mx-auto flex max-w-2xl items-end gap-2">
          <textarea rows={1} value={text} disabled={disabled || busy}
            placeholder={disabled ? disabledReason : "Ask a question about your data…"}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(); } }}
            className="flex-1 resize-none rounded-lg border border-line px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-accent/30 disabled:bg-canvas" />
          <button className="btn-primary" onClick={submit} disabled={disabled || busy || !text.trim()}>
            {busy ? "…" : "Ask"}
          </button>
        </div>
      </div>
    </div>
  );
}

function MiniTable({ columns, rows }: { columns: string[]; rows: Record<string, unknown>[] }) {
  return (
    <div className="mt-3 max-h-56 overflow-auto rounded-lg border border-line">
      <table className="w-full text-sm">
        <thead className="bg-canvas text-left text-muted">
          <tr>{columns.map((c) => <th key={c} className="px-3 py-1.5 font-medium">{c}</th>)}</tr>
        </thead>
        <tbody>
          {rows.slice(0, 50).map((r, i) => (
            <tr key={i} className="border-t border-line">
              {columns.map((c) => <td key={c} className="px-3 py-1.5 font-mono text-xs">{String(r[c] ?? "")}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
