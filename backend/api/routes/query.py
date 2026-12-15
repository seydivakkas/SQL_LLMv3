from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status

from backend.analytics.chart_recommender import ChartRecommender
from backend.connections.introspector import SchemaIntrospector
from backend.connections.pg_pool import PostgresPoolManager
from backend.core.contracts import (
    QueryExecutionResult,
    QueryRequest,
    QueryResponse,
    SchemaSnapshot,
    UserContext,
)
from backend.semantic.linker import SchemaLinker, SemanticCatalogPort
from backend.sql_agent.llm_provider import LLMProvider
from backend.sql_agent.pipeline import SQLAgentPipeline
from backend.sql_agent.validator import SQLValidator

router = APIRouter(prefix="/api/v1", tags=["query"])


class DeterministicSummarizer:
    def summarize(
        self,
        question: str,
        result: QueryExecutionResult,
        llm_explanation: str | None = None,
    ) -> str:
        if result.row_count == 0:
            return "Sorgu başarıyla çalıştı ancak belirtilen kriterlere uyan kayıt bulunamadı."

        prefix = f"{llm_explanation.rstrip('.')}. " if llm_explanation else ""
        if result.row_count == 1 and len(result.columns) <= 2:
            pairs = ", ".join(
                f"{col}: {result.rows[0].get(col)}" for col in result.columns
            )
            return f"{prefix}Sonuç — {pairs}."

        trunc_note = " (ilk satırlar gösteriliyor)" if result.truncated else ""
        return (
            f"{prefix}Toplam {result.row_count} satır ve {len(result.columns)} sütun "
            f"döndürüldü{trunc_note} ({result.execution_ms} ms)."
        )


@dataclass(slots=True)
class AppContainer:
    pool_manager: PostgresPoolManager
    introspector: SchemaIntrospector
    catalog: SemanticCatalogPort
    llm: LLMProvider
    chart_recommender: ChartRecommender
    summarizer: DeterministicSummarizer
    max_estimated_cost: float = 100_000.0


def get_container(request: Request) -> AppContainer:
    container: AppContainer | None = getattr(request.app.state, "container", None)
    if container is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Uygulama servisleri henüz başlatılmadı.",
        )
    return container


def get_current_user(request: Request) -> UserContext:
    user: UserContext | None = getattr(request.state, "user", None)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Oturum doğrulanamadı.",
        )
    return user


@router.post("/query", response_model=QueryResponse)
async def run_natural_language_query(
    payload: QueryRequest,
    user: UserContext = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> QueryResponse:
    linker = SchemaLinker(
        schema_provider=container.introspector,
        catalog=container.catalog,
    )
    validator = SQLValidator(
        explain_port=container.pool_manager.explain_adapter(payload.connection_id),
        max_estimated_cost=container.max_estimated_cost,
    )
    pipeline = SQLAgentPipeline(
        linker=linker,
        llm=container.llm,
        validator=validator,
        executor=container.pool_manager,
        chart_recommender=container.chart_recommender,
        summarizer=container.summarizer,
    )
    return await pipeline.run(payload, user)


@router.get("/connections/{connection_id}/schema", response_model=SchemaSnapshot)
async def get_authorized_schema(
    connection_id: UUID,
    refresh: bool = False,
    user: UserContext = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> SchemaSnapshot:
    snapshot = await container.introspector.get_schema(
        connection_id, force_refresh=refresh
    )
    tables, fks = SchemaLinker._apply_scope(snapshot, user.scope)
    return snapshot.model_copy(update={"tables": tables, "foreign_keys": fks})
