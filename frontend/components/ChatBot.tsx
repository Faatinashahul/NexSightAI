"use client";

import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";

interface Msg { q: string; a: string; pending?: boolean; }

export function ChatBot({ datasetId, datasetName }: { datasetId: string | null; datasetName?: string }) {
  const [open, setOpen] = useState(false);
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth" }); }, [msgs, open]);

  async function send() {
    const q = text.trim();
    if (!q || busy) return;
    if (!datasetId) { setMsgs((m) => [...m, { q, a: "Pick a dataset first (Data sources)." }]); setText(""); return; }
    setText(""); setBusy(true);
    setMsgs((m) => [...m, { q, a: "", pending: true }]);
    try {
      const r = await api.ask(datasetId, q);
      setMsgs((m) => [...m.slice(0, -1), { q, a: r.answer || "(no answer)" }]);
    } catch (e) {
      setMsgs((m) => [...m.slice(0, -1), { q, a: `Couldn't answer: ${(e as Error).message}` }]);
    } finally { setBusy(false); }
  }

  if (!open) {
    return (
      <button onClick={() => setOpen(true)} title="Ask DIOS"
        className="fixed bottom-5 right-5 z-40 grid h-13 w-13 place-items-center rounded-full bg-accent text-white
                   shadow-lg hover:bg-accent-ink h-14 w-14">
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" /></svg>
      </button>
    );
  }

  return (
    <div className="fixed bottom-5 right-5 z-40 flex h-[26rem] w-80 flex-col overflow-hidden rounded-2xl border border-line bg-surface shadow-xl">
      <div className="flex items-center justify-between border-b border-line bg-accent px-4 py-2.5 text-white">
        <div className="min-w-0">
          <p className="text-sm font-semibold">Ask DIOS</p>
          <p className="truncate text-[11px] text-white/80">{datasetName ?? "no dataset selected"}</p>
        </div>
        <button onClick={() => setOpen(false)} className="text-white/80 hover:text-white text-lg leading-none">×</button>
      </div>

      <div className="flex-1 overflow-y-auto px-3 py-3 space-y-3">
        {msgs.length === 0 && (
          <p className="mt-6 text-center text-xs text-muted">Ask anything about your data — e.g. “count visits by diagnosis”.</p>
        )}
        {msgs.map((m, i) => (
          <div key={i} className="space-y-1.5">
            <div className="ml-auto max-w-[85%] rounded-2xl rounded-br-sm bg-accent-soft px-3 py-1.5 text-xs text-accent-ink w-fit">{m.q}</div>
            <div className="mr-auto max-w-[90%] rounded-2xl rounded-bl-sm bg-canvas px-3 py-1.5 text-xs text-ink">
              {m.pending ? <span className="text-muted">thinking…</span> : m.a}
            </div>
          </div>
        ))}
        <div ref={endRef} />
      </div>

      <div className="border-t border-line p-2">
        <div className="flex items-end gap-1.5">
          <textarea rows={1} value={text} disabled={busy}
            placeholder={datasetId ? "Ask a question…" : "Select a dataset first"}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }}
            className="flex-1 resize-none rounded-lg border border-line px-2.5 py-1.5 text-xs focus:outline-none focus:ring-2 focus:ring-accent/30" />
          <button className="btn-primary !px-3 !py-1.5 text-xs" onClick={send} disabled={busy || !text.trim()}>
            {busy ? "…" : "Ask"}
          </button>
        </div>
      </div>
    </div>
  );
}
