export type ChartType =
  | "kpi" | "line" | "area" | "bar" | "hbar" | "pie" | "donut" | "scatter" | "table" | "decision";

export interface DataSource {
  id: string;
  name: string;
  type: string;
  table: string | null;
  row_count: number | null;
}

export interface IngestionJob {
  id: string;
  data_source_id: string;
  status: "pending" | "storing_raw" | "validating" | "loading" | "completed" | "failed";
  error: string | null;
}

export interface SemanticColumn {
  name: string;
  data_type: string;
  role: "measure" | "dimension" | "time" | "identifier";
  business_term: string | null;
}

export interface Semantics {
  data_source_id: string;
  domain: string | null;
  source: string;
  tables: { table: string; columns: SemanticColumn[]; primary_key: string[] }[];
  relationships?: { left: string; right: string; kind: string }[];
}

export interface Dataset {
  id: string;
  name: string;
  kind: "source" | "group";
  row_count?: number | null;
  member_count?: number;
  origin?: string;
  source_url?: string | null;
}

export interface DatasetMember { id: string; name: string; table: string; }

export interface ResolvedDataset {
  id: string;
  name: string;
  kind: "source" | "group";
  tables: string[];
  members: DatasetMember[];
}

export interface AssistantAnswer {
  answer: string;
  sql: string;
  columns: string[];
  rows: Record<string, unknown>[];
  chart: { chart_type: ChartType; encoding: { x?: string; y?: string; value?: string } } | null;
}

export interface Widget {
  id: string;
  title: string;
  chart_type: ChartType;
  encoding: { x?: string; y?: string; value?: string };
  grid?: { x: number; y: number; w: number; h: number };
  columns: string[];
  rows: Record<string, unknown>[];
  sql?: string;
  rationale?: string | null;
  note?: string | null;
}

export interface RenderedDashboard {
  dashboard_id: string;
  data_source_id: string;
  title: string;
  domain: string | null;
  widgets: Widget[];
}

export interface DashboardSummary {
  dashboard_id: string;
  title: string;
  domain: string | null;
  data_source_id?: string;
}

export interface CatalogEntry {
  type: ChartType;
  label: string;
  description: string;
  measures: { min: number; max: number };
  dimensions: { min: number; max: number };
  needs_time: boolean;
}

export interface WidgetRequest {
  chart_type: ChartType;
  title?: string;
  table?: string | null;
  measures: string[];
  dimensions: string[];
  time_column?: string | null;
  time_grain?: string;
  limit?: number;
}

export interface NewAlert {
  dataset_id: string;
  name: string;
  dashboard_id?: string | null;
  agg?: "count" | "sum" | "avg" | "max" | "min";
  column?: string | null;
  op?: ">" | ">=" | "<" | "<=" | "==";
  threshold?: number;
  metric_sql?: string | null;
  widget_title?: string | null;
  description?: string | null;   // natural-language condition
}
export interface AlertRule extends NewAlert { id: string; }
export interface AlertStatus {
  id: string; name: string; dataset_id: string; value: number;
  triggered: boolean; message: string; op: string; threshold: number;
  widget_title?: string | null;
  dashboard_id?: string | null;
  description?: string | null;
}
