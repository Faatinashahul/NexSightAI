"use client";

import { useState } from "react";

interface Props {
  busy: boolean;
  onCustom: () => void;
  onAi: (prompt: string) => void;
  onClose: () => void;
}

export function NewWorkspaceModal({ busy, onCustom, onAi, onClose }: Props) {
  const [mode, setMode] = useState<"choose" | "ai">("choose");
  const [prompt, setPrompt] = useState("");

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/30 p-4" onClick={onClose}>
      <div className="card w-full max-w-lg p-5" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold">New workspace</h2>
          <button className="text-muted hover:text-ink" onClick={onClose}>×</button>
        </div>

        {mode === "choose" ? (
          <div className="mt-4 grid grid-cols-2 gap-3">
            <button onClick={onCustom} disabled={busy}
              className="rounded-xl border border-line p-4 text-left hover:border-accent/40 hover:bg-accent-soft/40 transition-colors disabled:opacity-50">
              <p className="font-medium text-ink">Custom</p>
              <p className="mt-1 text-sm text-muted">Start empty and add widgets one by one with + Add widget.</p>
            </button>
            <button onClick={() => setMode("ai")} disabled={busy}
              className="rounded-xl border border-line p-4 text-left hover:border-accent/40 hover:bg-accent-soft/40 transition-colors disabled:opacity-50">
              <p className="font-medium text-ink">AI-assisted</p>
              <p className="mt-1 text-sm text-muted">Describe what you want and let the assistant build the whole dashboard.</p>
            </button>
          </div>
        ) : (
          <div className="mt-4">
            <p className="eyebrow mb-1.5">Describe the dashboard</p>
            <textarea
              rows={4} value={prompt} onChange={(e) => setPrompt(e.target.value)} autoFocus
              placeholder={'e.g. "one widget comparing repair cost by ward, another for cost over time" — or "I need to decide where to send repair crews; build a dashboard with a decision widget"'}
              className="w-full resize-none rounded-lg border border-line px-3 py-2 text-sm
                         focus:outline-none focus:ring-2 focus:ring-accent/30"
            />
            <div className="mt-4 flex justify-between">
              <button className="btn-ghost" onClick={() => setMode("choose")}>← Back</button>
              <button className="btn-primary" disabled={busy || !prompt.trim()} onClick={() => onAi(prompt.trim())}>
                {busy ? "Building…" : "Build it"}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
