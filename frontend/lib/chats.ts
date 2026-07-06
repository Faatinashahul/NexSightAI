"use client";

import type { AssistantAnswer } from "./types";

export interface AskEntry {
  question: string;
  answer: AssistantAnswer;
}

export interface ChatSession {
  id: string;
  title: string;
  entries: AskEntry[];
  createdAt: number;
}

const key = (datasetId: string) => `dios_chats_${datasetId}`;

export function loadSessions(datasetId: string): ChatSession[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(key(datasetId));
    return raw ? (JSON.parse(raw) as ChatSession[]) : [];
  } catch {
    return [];
  }
}

export function saveSessions(datasetId: string, sessions: ChatSession[]) {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(key(datasetId), JSON.stringify(sessions.slice(0, 50)));
  } catch {
    /* storage full or unavailable — non-fatal for a demo */
  }
}

export function newSession(): ChatSession {
  return { id: `c_${Date.now()}`, title: "New chat", entries: [], createdAt: Date.now() };
}
