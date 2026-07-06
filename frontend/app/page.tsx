"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import type {
  CatalogEntry, DashboardSummary, Dataset, RenderedDashboard, ResolvedDataset,
  Semantics, Widget, WidgetRequest,
} from "@/lib/types";
import { loadSessions, saveSessions, newSession, type ChatSession } from "@/lib/chats";
import { splitQuestions } from "@/lib/split";
import type { DateRange } from "@/lib/dates";
import { TopBar } from "@/components/TopBar";
import { PreviousChats } from "@/components/PreviousChats";
import { AssistantView } from "@/components/AssistantView";
import { DashboardCanvas } from "@/components/DashboardCanvas";
import { ContextPanel } from "@/components/ContextPanel";
import { WidgetBuilderModal } from "@/components/WidgetBuilderModal";
import { NewWorkspaceModal } from "@/components/NewWorkspaceModal";
import { SettingsModal } from "@/components/SettingsModal";
import { DataSourcesView } from "@/components/DataSourcesView";
import { ChatBot } from "@/components/ChatBot";

export default function Home() {
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [activeDatasetId, setActiveDatasetId] = useState<string | null>(null);
  const [datasetMeta, setDatasetMeta] = useState<ResolvedDataset | null>(null);
  const [semantics, setSemantics] = useState<Semantics | null>(null);

  const [dashboards, setDashboards] = useState<DashboardSummary[]>([]);
  const [activeDashboard, setActiveDashboard] = useState<RenderedDashboard | null>(null);
  const [catalog, setCatalog] = useState<CatalogEntry[]>([]);

  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);

  const [uploading, setUploading] = useState(false);
  const [creatingGroup, setCreatingGroup] = useState(false);
  const [understanding, setUnderstanding] = useState(false);
  const [building, setBuilding] = useState(false);
  const [asking, setAsking] = useState(false);
  const [canvasLoading, setCanvasLoading] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [dataView, setDataView] = useState(false);
  const [builderOpen, setBuilderOpen] = useState(false);
  const [newOpen, setNewOpen] = useState(false);
  const [addingWidget, setAddingWidget] = useState(false);
  const [rightHidden, setRightHidden] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [dateRange, setDateRange] = useState<DateRange | null>(null);

  const refreshDatasets = useCallback(async () => setDatasets(await api.listDatasets()), []);
  const refreshDashboards = useCallback(async () => setDashboards(await api.listDashboards()), []);

  useEffect(() => {
    refreshDatasets().catch(() => {});
    refreshDashboards().catch(() => {});
    api.getCatalog().then(setCatalog).catch(() => {});
  }, [refreshDatasets, refreshDashboards]);

  useEffect(() => {
    if (!activeDatasetId) { setSemantics(null); setDatasetMeta(null); setSessions([]); setActiveSessionId(null); return; }
    api.getSemantics(activeDatasetId).then(setSemantics).catch(() => setSemantics(null));
    api.datasetTables(activeDatasetId).then(setDatasetMeta).catch(() => setDatasetMeta(null));
    const loaded = loadSessions(activeDatasetId);
    setSessions(loaded);
    setActiveSessionId(loaded[0]?.id ?? null);
  }, [activeDatasetId]);

  const cols = useMemo(() => {
    const all = semantics?.tables.flatMap((t) => t.columns) ?? [];
    return {
      measures: all.filter((c) => c.role === "measure").map((c) => c.name),
      dimensions: all.filter((c) => c.role === "dimension").map((c) => c.name),
      time: all.filter((c) => c.role === "time").map((c) => c.name),
    };
  }, [semantics]);

  const dashboardsForDataset = useMemo(
    () => dashboards.filter((d) => d.data_source_id === activeDatasetId),
    [dashboards, activeDatasetId]);

  const activeSession = sessions.find((s) => s.id === activeSessionId) ?? null;
  const entries = activeSession?.entries ?? [];

  const graphs: Widget[] = useMemo(() =>
    entries.filter((e) => e.answer.chart).map((e, i) => ({
      id: `g_${activeSessionId}_${i}`, title: e.question,
      chart_type: e.answer.chart!.chart_type, encoding: e.answer.chart!.encoding,
      columns: e.answer.columns, rows: e.answer.rows, sql: e.answer.sql,
    })).reverse(), [entries, activeSessionId]);

  function persist(next: ChatSession[]) {
    setSessions(next);
    if (activeDatasetId) saveSessions(activeDatasetId, next);
  }

  function selectDataset(id: string) {
    setActiveDatasetId(id); setActiveDashboard(null);
  }

  async function onUpload(files: File[]): Promise<{ id: string; name: string }[]> {
    setUploading(true); setNotice(null);
    const uploaded: { id: string; name: string }[] = [];
    try {
      for (const file of files) {
        const name = file.name.replace(/\.[^.]+$/, "");
        const job = await api.uploadFile(name, file);
        if (job.status === "failed") setNotice(`“${file.name}” failed: ${job.error ?? "validation error"}`);
        else uploaded.push({ id: job.data_source_id, name });
      }
      await refreshDatasets();
      return uploaded;
    } catch (e) { setNotice(`Upload failed: ${(e as Error).message}`); return uploaded; }
    finally { setUploading(false); }
  }

  async function createDataset(name: string, ids: string[]) {
    setCreatingGroup(true); setNotice(null);
    try {
      const { id } = await api.createGroup(name, ids);
      await refreshDatasets(); selectDataset(id); setSettingsOpen(false);
    } catch (e) { setNotice(`Couldn't create dataset: ${(e as Error).message}`); }
    finally { setCreatingGroup(false); }
  }

  async function ingestFromUrl(name: string, url: string) {
    setCreatingGroup(true); setNotice(null);
    try {
      const job = await api.ingestUrl(name, url);
      if (job.status === "failed") { setNotice(`Load failed: ${job.error ?? "error"}`); return; }
      await createDataset(name, [job.data_source_id]);
    } catch (e) { setNotice(`Couldn't load that URL: ${(e as Error).message}`); }
    finally { setCreatingGroup(false); }
  }

  async function refreshSource(id: string) {
    setNotice(null);
    try { await api.refreshSource(id); await refreshDatasets(); }
    catch (e) { setNotice(`Couldn't refresh: ${(e as Error).message}`); }
  }

  async function deleteDataset(id: string) {
    setNotice(null);
    try {
      await api.deleteDataset(id);
      if (activeDatasetId === id) { setActiveDatasetId(null); setActiveDashboard(null); }
      await refreshDatasets();
    } catch (e) { setNotice(`Couldn't delete: ${(e as Error).message}`); }
  }

  async function deleteDashboard(id: string) {
    setNotice(null);
    if (!confirm("Delete this dashboard? This can't be undone.")) return;
    try {
      await api.deleteDashboard(id);
      if (activeDashboard?.dashboard_id === id) setActiveDashboard(null);
      await refreshDashboards();
    } catch (e) { setNotice(`Couldn't delete: ${(e as Error).message}`); }
  }

  async function registerCloud(name: string, uri: string, format: string) {
    setCreatingGroup(true); setNotice(null);
    try {
      const job = await api.registerCloud(name, uri, format);
      if (job.status === "failed") { setNotice(`Load failed: ${job.error ?? "error"}`); return; }
      await createDataset(name, [job.data_source_id]);
    } catch (e) { setNotice(`Couldn't register that file: ${(e as Error).message}`); }
    finally { setCreatingGroup(false); }
  }

  async function onUnderstand() {
    if (!activeDatasetId) return;
    setUnderstanding(true); setNotice(null);
    try { setSemantics(await api.understand(activeDatasetId)); }
    catch (e) { setNotice(`Understanding failed: ${(e as Error).message}`); }
    finally { setUnderstanding(false); }
  }

  async function onAsk(raw: string) {
    if (!activeDatasetId) return;
    const questions = splitQuestions(raw);
    // ensure a session exists
    let session = activeSession;
    let working = sessions;
    if (!session) {
      session = newSession();
      working = [session, ...sessions];
      setActiveSessionId(session.id);
    }
    setAsking(true); setNotice(null);
    let anyChart = false;
    for (const q of questions) {
      let entry;
      try {
        const answer = await api.ask(activeDatasetId, q, dateRange);
        if (answer.chart) anyChart = true;
        entry = { question: q, answer };
      } catch (e) {
        entry = { question: q, answer: {
          answer: `I couldn't answer that: ${(e as Error).message}`,
          sql: "", columns: [], rows: [], chart: null } };
      }
      session = {
        ...session,
        title: session.entries.length === 0 ? q.slice(0, 40) : session.title,
        entries: [...session.entries, entry],
      };
      working = working.map((s) => (s.id === session!.id ? session! : s));
      persist(working);   // show each answer as it lands
    }
    if (anyChart) setRightHidden(false);
    setAsking(false);
  }

  function newChat() {
    const s = newSession();
    persist([s, ...sessions]); setActiveSessionId(s.id); setActiveDashboard(null);
  }
  function selectSession(id: string) { setActiveSessionId(id); setActiveDashboard(null); }
  function deleteSession(id: string) {
    const next = sessions.filter((s) => s.id !== id);
    persist(next);
    if (activeSessionId === id) setActiveSessionId(next[0]?.id ?? null);
  }

  async function onOpenDashboard(id: string) {
    setCanvasLoading(true); setNotice(null);
    try {
      const rendered = await api.openDashboard(id, dateRange);
      setActiveDashboard(rendered); setActiveDatasetId(rendered.data_source_id);
    } catch (e) { setNotice(`Couldn't open workspace: ${(e as Error).message}`); }
    finally { setCanvasLoading(false); }
  }

  async function changeDateRange(r: DateRange | null) {
    setDateRange(r);
    if (activeDashboard) {
      setCanvasLoading(true);
      try {
        setActiveDashboard(await api.openDashboard(activeDashboard.dashboard_id, r));
      } catch (e) { setNotice(`Couldn't apply date range: ${(e as Error).message}`); }
      finally { setCanvasLoading(false); }
    }
  }

  async function createCustomWorkspace() {
    if (!activeDatasetId) return;
    setBuilding(true); setNotice(null);
    try { const r = await api.createBlank(activeDatasetId, "Untitled workspace"); setActiveDashboard(r); await refreshDashboards(); setNewOpen(false); }
    catch (e) { setNotice(`Couldn't create workspace: ${(e as Error).message}`); }
    finally { setBuilding(false); }
  }
  async function createAiWorkspace(prompt: string) {
    if (!activeDatasetId) return;
    setBuilding(true); setNotice(null);
    try {
      const { dashboard_id } = await api.createDashboard(activeDatasetId, prompt);
      const r = await api.openDashboard(dashboard_id);
      setActiveDashboard(r); await refreshDashboards(); setNewOpen(false);
    } catch (e) { setNotice(`Couldn't build that workspace: ${(e as Error).message}`); }
    finally { setBuilding(false); }
  }

  async function addCustomWidget(req: WidgetRequest) { await mutate(() => api.addWidget(activeDashboard!.dashboard_id, req)); }
  async function addAiWidget(request: string) { await mutate(() => api.addAiWidget(activeDashboard!.dashboard_id, request)); }
  async function addDecisionWidget(goal: string) { await mutate(() => api.addDecisionWidget(activeDashboard!.dashboard_id, goal)); }

  async function mutate(fn: () => Promise<RenderedDashboard>) {
    if (!activeDashboard) return;
    setAddingWidget(true); setNotice(null);
    try { setActiveDashboard(await fn()); setBuilderOpen(false); }
    catch (e) { setNotice(`Couldn't add widget: ${(e as Error).message}`); }
    finally { setAddingWidget(false); }
  }

  async function onRemoveWidget(id: string) {
    if (!activeDashboard) return;
    try { setActiveDashboard(await api.removeWidget(activeDashboard.dashboard_id, id)); }
    catch (e) { setNotice(`Couldn't remove widget: ${(e as Error).message}`); }
  }
  async function onRename(title: string) {
    if (!activeDashboard) return;
    try { setActiveDashboard(await api.renameDashboard(activeDashboard.dashboard_id, title)); await refreshDashboards(); }
    catch (e) { setNotice(`Couldn't rename: ${(e as Error).message}`); }
  }
  const onInsight = useCallback(async (widgetId: string) => {
    if (!activeDashboard) return "";
    return api.widgetInsight(activeDashboard.dashboard_id, widgetId);
  }, [activeDashboard]);

  const hasDataset = !!activeDatasetId;
  const isGroup = datasetMeta?.kind === "group";
  const needsUnderstanding = hasDataset && !semantics;
  const ready = hasDataset && !needsUnderstanding;
  const disabledReason = !hasDataset
    ? "Choose a dataset in the top bar (or upload one in settings)."
    : needsUnderstanding ? "Run understanding first (sidebar)." : "";
  const canAddWidget = !!activeDashboard && !!semantics;

  return (
    <div className="flex h-screen flex-col">
      <TopBar
        datasets={datasets} activeDatasetId={activeDatasetId} onSelectDataset={selectDataset}
        onOpenSettings={() => setSettingsOpen(true)}
        dashboards={dashboardsForDataset} activeDashboardId={activeDashboard?.dashboard_id ?? null}
        onOpenDashboard={(id) => { setDataView(false); onOpenDashboard(id); }}
        onAssistant={() => { setDataView(false); setActiveDashboard(null); }}
        onNewWorkspace={() => setNewOpen(true)} canCreate={ready}
        dateRange={dateRange} onDateRange={changeDateRange}
        dataView={dataView} onData={() => { setDataView(true); setActiveDashboard(null); }}
      />

      <div className="flex min-h-0 flex-1">
        {!activeDashboard && !dataView && (
          <PreviousChats sessions={sessions} activeId={activeSessionId}
            onSelect={selectSession} onNew={newChat} onDelete={deleteSession} />
        )}

        <main className="flex min-w-0 flex-1 flex-col bg-canvas">
          {notice && (
            <div className="mx-6 mt-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-2 text-sm text-amber-800">{notice}</div>
          )}
          {dataView ? (
            <DataSourcesView datasets={datasets} onAdd={() => setSettingsOpen(true)}
              onUse={(id) => { selectDataset(id); setDataView(false); }} onRefresh={refreshSource} onDelete={deleteDataset} />
          ) : activeDashboard ? (
            <DashboardCanvas dashboard={activeDashboard} loading={canvasLoading} hasSource={hasDataset}
              canAddWidget={canAddWidget} onAddWidget={() => setBuilderOpen(true)}
              onRemoveWidget={onRemoveWidget} onRename={onRename} onInsight={onInsight} onDelete={deleteDashboard} />
          ) : (
            <AssistantView entries={entries} busy={asking} disabled={!ready}
              disabledReason={disabledReason} onAsk={onAsk} />
          )}
        </main>

        {!dataView && (
          <ContextPanel
            semantics={semantics} needsUnderstanding={needsUnderstanding} understanding={understanding}
            onUnderstand={onUnderstand} hasDataset={hasDataset} isGroup={isGroup}
            graphs={graphs} onClearGraphs={newChat} datasetId={activeDatasetId}
            hidden={rightHidden} onToggle={() => setRightHidden((h) => !h)}
            dashboardView={activeDashboard}
          />
        )}
      </div>

      {settingsOpen && (
        <SettingsModal datasets={datasets} uploading={uploading} creatingGroup={creatingGroup}
          onUpload={onUpload} onCreateDataset={createDataset} onIngestUrl={ingestFromUrl}
          onRegisterCloud={registerCloud} onClose={() => setSettingsOpen(false)} />
      )}
      <ChatBot datasetId={activeDatasetId} datasetName={datasets.find((d) => d.id === activeDatasetId)?.name} />
      {newOpen && (
        <NewWorkspaceModal busy={building} onCustom={createCustomWorkspace}
          onAi={createAiWorkspace} onClose={() => setNewOpen(false)} />
      )}
      {builderOpen && (
        <WidgetBuilderModal catalog={catalog} measures={cols.measures} dimensions={cols.dimensions}
          timeColumns={cols.time} members={datasetMeta?.members ?? []} busy={addingWidget}
          onAddCustom={addCustomWidget} onAddAi={addAiWidget} onAddDecision={addDecisionWidget}
          onClose={() => setBuilderOpen(false)} />
      )}
    </div>
  );
}
