"use client";

import type { ChatSession } from "@/lib/chats";

interface Props {
  sessions: ChatSession[];
  activeId: string | null;
  onSelect: (id: string) => void;
  onNew: () => void;
  onDelete: (id: string) => void;
}

export function PreviousChats({ sessions, activeId, onSelect, onNew, onDelete }: Props) {
  return (
    <aside className="flex w-[230px] shrink-0 flex-col border-r border-line bg-surface">
      <div className="p-3 border-b border-line">
        <button className="btn-primary w-full" onClick={onNew}>+ New chat</button>
      </div>
      <div className="flex-1 overflow-y-auto p-2">
        <p className="eyebrow px-2 py-1">Previous chats</p>
        {sessions.length === 0 && <p className="px-2 text-xs text-muted">No chats yet.</p>}
        {sessions.map((s) => (
          <div key={s.id}
            className={`group flex items-center gap-1 rounded-lg px-2 py-1.5 cursor-pointer ${
              s.id === activeId ? "bg-accent-soft" : "hover:bg-line/50"}`}
            onClick={() => onSelect(s.id)}>
            <div className="min-w-0 flex-1">
              <p className={`truncate text-sm ${s.id === activeId ? "text-accent-ink font-medium" : "text-ink"}`}>{s.title}</p>
              <p className="text-[10px] text-muted">{new Date(s.createdAt).toLocaleDateString()} · {s.entries.length} Q</p>
            </div>
            <button onClick={(e) => { e.stopPropagation(); onDelete(s.id); }}
              className="text-muted opacity-0 group-hover:opacity-100 hover:text-rose-500 text-sm">×</button>
          </div>
        ))}
      </div>
    </aside>
  );
}
