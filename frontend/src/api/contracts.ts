// Backend backend/core/contracts.py ile birebir uyumlu TypeScript sözleşmeleri

export type ChartType = "table" | "kpi" | "bar" | "line" | "pie" | "scatter";
export type ValueFormat = "number" | "currency" | "percent" | "date" | "text";
export type QueryStatus = "completed" | "needs_clarification" | "rejected" | "error";

export interface ConversationTurn {
  role: "user" | "assistant";
  content: string;
  sql?: string | null;
}

export interface QueryRequest {
  connection_id: string;
  question: string;
  conversation_id?: string | null;
  history?: ConversationTurn[];
  clarification_choice?: string | null;
  preferred_chart?: ChartType | null;
}

export interface ClarificationPrompt {
  question: string;
  options: string[];
}

export interface ChartSpec {
  chart_type: ChartType;
  title: string;
  x_field?: string | null;
  y_fields: string[];
  series_field?: string | null;
  value_format: ValueFormat;
}

export interface QueryExecutionResult {
  columns: string[];
  column_types: Record<string, string>;
  rows: Record<string, unknown>[];
  row_count: number;
  truncated: boolean;
  execution_ms: number;
}

export interface QueryResponse {
  query_id: string;
  conversation_id: string;
  status: QueryStatus;
  sql?: string | null;
  explanation?: string | null;
  clarification?: ClarificationPrompt | null;
  data?: QueryExecutionResult | null;
  chart?: ChartSpec | null;
  warnings: string[];
  error_message?: string | null;
  retries_used: number;
  total_ms: number;
}

export interface ColumnMeta {
  name: string;
  data_type: string;
  nullable: boolean;
  is_pk: boolean;
  description?: string | null;
  sample_values: string[];
}

export interface ForeignKeyEdge {
  from_table: string;
  from_column: string;
  to_table: string;
  to_column: string;
}

export interface TableMeta {
  schema_name: string;
  name: string;
  description?: string | null;
  row_estimate?: number | null;
  columns: ColumnMeta[];
}

export interface SchemaSnapshot {
  connection_id: string;
  captured_at: string;
  tables: TableMeta[];
  foreign_keys: ForeignKeyEdge[];
}

export interface PinnedCard {
  id: string;
  title: string;
  question: string;
  sql: string;
  chart: ChartSpec;
  data: QueryExecutionResult;
  pinnedAt: string;
}
