from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class UserRole(StrEnum):
    ADMIN = "admin"
    ANALYST = "analyst"
    VIEWER = "viewer"


class DataAccessScope(BaseModel):
    model_config = ConfigDict(frozen=True)

    tenant_id: UUID
    allowed_schemas: list[str] = Field(default_factory=lambda: ["public"])
    allowed_tables: list[str] | None = None
    blocked_columns: dict[str, list[str]] = Field(default_factory=dict)
    max_rows: int = Field(default=1000, ge=1, le=10000)
    timeout_ms: int = Field(default=10_000, ge=1000, le=60_000)


class UserContext(BaseModel):
    model_config = ConfigDict(frozen=True)

    user_id: UUID
    email: str
    role: UserRole
    scope: DataAccessScope


class ColumnMeta(BaseModel):
    name: str
    data_type: str
    nullable: bool = True
    is_pk: bool = False
    description: str | None = None
    sample_values: list[str] = Field(default_factory=list, max_length=5)


class ForeignKeyEdge(BaseModel):
    from_table: str
    from_column: str
    to_table: str
    to_column: str


class TableMeta(BaseModel):
    schema_name: str = "public"
    name: str
    description: str | None = None
    row_estimate: int | None = None
    columns: list[ColumnMeta] = Field(default_factory=list)


class SchemaSnapshot(BaseModel):
    connection_id: UUID
    captured_at: datetime
    tables: list[TableMeta]
    foreign_keys: list[ForeignKeyEdge] = Field(default_factory=list)


class MetricDefinition(BaseModel):
    id: UUID
    name: str
    aliases: list[str] = Field(default_factory=list)
    sql_expression: str
    default_filters: list[str] = Field(default_factory=list)
    description: str | None = None


class VerifiedExample(BaseModel):
    id: UUID
    question: str
    sql: str
    tables_used: list[str] = Field(default_factory=list)


class LinkedContext(BaseModel):
    tables: list[TableMeta]
    join_paths: list[ForeignKeyEdge] = Field(default_factory=list)
    metrics: list[MetricDefinition] = Field(default_factory=list)
    examples: list[VerifiedExample] = Field(default_factory=list)
    synonyms_matched: dict[str, str] = Field(default_factory=dict)


class ChartType(StrEnum):
    TABLE = "table"
    KPI = "kpi"
    BAR = "bar"
    LINE = "line"
    PIE = "pie"
    SCATTER = "scatter"


class ConversationTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str
    sql: str | None = None


class QueryRequest(BaseModel):
    connection_id: UUID
    question: str = Field(min_length=2, max_length=2000)
    conversation_id: UUID | None = None
    history: list[ConversationTurn] = Field(default_factory=list, max_length=6)
    clarification_choice: str | None = None
    preferred_chart: ChartType | None = None


class ClarificationPrompt(BaseModel):
    question: str
    options: list[str] = Field(min_length=2, max_length=5)


class ValidationIssue(BaseModel):
    code: str
    message: str
    severity: Literal["error", "warning"] = "error"


class ValidationResult(BaseModel):
    is_valid: bool
    normalized_sql: str | None = None
    tables_referenced: list[str] = Field(default_factory=list)
    estimated_cost: float | None = None
    issues: list[ValidationIssue] = Field(default_factory=list)


class ChartSpec(BaseModel):
    chart_type: ChartType
    title: str
    x_field: str | None = None
    y_fields: list[str] = Field(default_factory=list)
    series_field: str | None = None
    value_format: Literal["number", "currency", "percent", "date", "text"] = "number"


class QueryExecutionResult(BaseModel):
    columns: list[str]
    column_types: dict[str, str] = Field(default_factory=dict)
    rows: list[dict[str, Any]]
    row_count: int
    truncated: bool = False
    execution_ms: int


class QueryStatus(StrEnum):
    COMPLETED = "completed"
    NEEDS_CLARIFICATION = "needs_clarification"
    REJECTED = "rejected"
    ERROR = "error"


class QueryResponse(BaseModel):
    query_id: UUID
    conversation_id: UUID
    status: QueryStatus
    sql: str | None = None
    explanation: str | None = None
    clarification: ClarificationPrompt | None = None
    data: QueryExecutionResult | None = None
    chart: ChartSpec | None = None
    warnings: list[str] = Field(default_factory=list)
    error_message: str | None = None
    retries_used: int = 0
    total_ms: int = 0


class DashboardCardCreate(BaseModel):
    dashboard_id: UUID
    title: str = Field(min_length=1, max_length=120)
    connection_id: UUID
    question: str
    sql: str
    chart: ChartSpec
    refresh_interval_minutes: int | None = Field(default=None, ge=5, le=1440)


class QueryFeedbackCreate(BaseModel):
    is_correct: bool
    corrected_sql: str | None = None
    note: str | None = Field(default=None, max_length=500)
    promote_to_verified_example: bool = False
