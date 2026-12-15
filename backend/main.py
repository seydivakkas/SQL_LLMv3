from __future__ import annotations

from contextlib import asynccontextmanager
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException

from backend.api.auth import Auth, CONNECTION
from backend.sql_agent.demo import DemoProvider

from backend.analytics.chart_recommender import ChartRecommender
from backend.api.routes.query import (
    AppContainer,
    DeterministicSummarizer,
    router as query_router,
)
from backend.connections.introspector import SchemaIntrospector
from backend.connections.pg_pool import PostgresPoolManager
from backend.core.config import Settings
from backend.semantic.linker import InMemorySemanticCatalog
from backend.sql_agent.llm_provider import OpenAICompatibleProvider


def create_app() -> FastAPI:
    settings = Settings()
    auth = Auth()

    async def resolve_dsn(_connection_id: UUID) -> str:
        if _connection_id != CONNECTION:
            raise HTTPException(403, "Bağlantı yetkisi yok.")
        return settings.default_pg_dsn

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        pool_manager = PostgresPoolManager(dsn_resolver=resolve_dsn)
        app.state.container = AppContainer(
            pool_manager=pool_manager,
            introspector=SchemaIntrospector(
                pool_manager=pool_manager,
                cache_ttl_seconds=settings.schema_cache_ttl_seconds,
            ),
            catalog=InMemorySemanticCatalog(),
            llm=DemoProvider() if auth.demo_sql else OpenAICompatibleProvider(
                base_url=settings.llm_base_url,
                model=settings.llm_model,
                api_key=settings.llm_api_key,
            ),
            chart_recommender=ChartRecommender(),
            summarizer=DeterministicSummarizer(),
            max_estimated_cost=settings.max_estimated_cost,
        )
        try:
            yield
        finally:
            await pool_manager.close_all()

    app = FastAPI(
        title="SQL_LLMv3 — TRSQL Clean Core",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.include_router(query_router, dependencies=[Depends(auth.authenticate)])

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
