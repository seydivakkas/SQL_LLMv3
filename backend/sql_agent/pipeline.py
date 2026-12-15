from __future__ import annotations

import time
from typing import Protocol
from uuid import UUID, uuid4

from backend.core.contracts import (
    ChartSpec,
    ChartType,
    DataAccessScope,
    LinkedContext,
    QueryExecutionResult,
    QueryRequest,
    QueryResponse,
    QueryStatus,
    UserContext,
)
from backend.sql_agent.llm_provider import LLMProvider
from backend.sql_agent.prompt_builder import (
    SYSTEM_PROMPT,
    build_repair_prompt,
    build_user_prompt,
)
from backend.sql_agent.validator import SQLValidator


class SchemaLinkerPort(Protocol):
    async def link(
        self,
        connection_id: UUID,
        question: str,
        scope: DataAccessScope,
    ) -> LinkedContext: ...


class QueryExecutorPort(Protocol):
    async def execute(
        self,
        connection_id: UUID,
        sql: str,
        scope: DataAccessScope,
    ) -> QueryExecutionResult: ...


class ChartRecommenderPort(Protocol):
    def recommend(
        self,
        question: str,
        result: QueryExecutionResult,
        preferred: ChartType | None = None,
    ) -> ChartSpec: ...


class SummarizerPort(Protocol):
    def summarize(
        self,
        question: str,
        result: QueryExecutionResult,
        llm_explanation: str | None = None,
    ) -> str: ...


class SQLAgentPipeline:
    def __init__(
        self,
        linker: SchemaLinkerPort,
        llm: LLMProvider,
        validator: SQLValidator,
        executor: QueryExecutorPort,
        chart_recommender: ChartRecommenderPort,
        summarizer: SummarizerPort,
        max_retries: int = 2,
    ) -> None:
        self._linker = linker
        self._llm = llm
        self._validator = validator
        self._executor = executor
        self._chart = chart_recommender
        self._summarizer = summarizer
        self._max_retries = max_retries

    async def run(
        self,
        req: QueryRequest,
        user: UserContext,
    ) -> QueryResponse:
        started = time.perf_counter()
        query_id = uuid4()
        conversation_id = req.conversation_id or uuid4()

        linked = await self._linker.link(
            connection_id=req.connection_id,
            question=req.question,
            scope=user.scope,
        )
        if not linked.tables:
            return QueryResponse(
                query_id=query_id,
                conversation_id=conversation_id,
                status=QueryStatus.REJECTED,
                error_message="Bu soru için erişim yetkiniz olan uygun bir tablo bulunamadı.",
                total_ms=self._elapsed_ms(started),
            )

        base_prompt = build_user_prompt(
            question=req.question,
            context=linked,
            history=req.history,
            clarification_choice=req.clarification_choice,
        )

        current_prompt = base_prompt
        last_sql: str | None = None
        last_errors: list[str] = []
        retries_used = 0

        for attempt in range(self._max_retries + 1):
            decision = await self._llm.generate_decision(SYSTEM_PROMPT, current_prompt)

            if decision.action == "clarify" and decision.clarification:
                return QueryResponse(
                    query_id=query_id,
                    conversation_id=conversation_id,
                    status=QueryStatus.NEEDS_CLARIFICATION,
                    clarification=decision.clarification,
                    retries_used=retries_used,
                    total_ms=self._elapsed_ms(started),
                )

            if not decision.sql:
                last_errors = ["Model geçerli bir SQL sorgusu üretmedi."]
                retries_used = attempt + 1
                current_prompt = build_repair_prompt(base_prompt, "", last_errors)
                continue

            last_sql = decision.sql
            validation = await self._validator.validate(decision.sql, user.scope)

            if not validation.is_valid:
                if self._validator.is_hard_security_rejection(validation):
                    return QueryResponse(
                        query_id=query_id,
                        conversation_id=conversation_id,
                        status=QueryStatus.REJECTED,
                        sql=last_sql,
                        error_message="; ".join(i.message for i in validation.issues),
                        retries_used=retries_used,
                        total_ms=self._elapsed_ms(started),
                    )

                last_errors = [i.message for i in validation.issues]
                if attempt < self._max_retries:
                    retries_used = attempt + 1
                    current_prompt = build_repair_prompt(base_prompt, last_sql, last_errors)
                    continue
                break

            safe_sql = validation.normalized_sql or decision.sql
            try:
                exec_result = await self._executor.execute(
                    connection_id=req.connection_id,
                    sql=safe_sql,
                    scope=user.scope,
                )
            except Exception as exc:
                last_errors = [f"Çalıştırma hatası: {exc}"]
                if attempt < self._max_retries:
                    retries_used = attempt + 1
                    current_prompt = build_repair_prompt(base_prompt, safe_sql, last_errors)
                    continue
                break

            chart = self._chart.recommend(
                question=req.question,
                result=exec_result,
                preferred=req.preferred_chart,
            )
            explanation = self._summarizer.summarize(
                question=req.question,
                result=exec_result,
                llm_explanation=decision.explanation,
            )

            warnings = []
            if exec_result.truncated:
                warnings.append(
                    f"Sonuç güvenlik sınırı gereği ilk {user.scope.max_rows} satırla sınırlandırıldı."
                )

            return QueryResponse(
                query_id=query_id,
                conversation_id=conversation_id,
                status=QueryStatus.COMPLETED,
                sql=safe_sql,
                explanation=explanation,
                data=exec_result,
                chart=chart,
                warnings=warnings,
                retries_used=retries_used,
                total_ms=self._elapsed_ms(started),
            )

        return QueryResponse(
            query_id=query_id,
            conversation_id=conversation_id,
            status=QueryStatus.ERROR,
            sql=last_sql,
            error_message="Sorgu doğrulanamadı: " + " | ".join(last_errors),
            retries_used=retries_used,
            total_ms=self._elapsed_ms(started),
        )

    @staticmethod
    def _elapsed_ms(started: float) -> int:
        return int((time.perf_counter() - started) * 1000)
