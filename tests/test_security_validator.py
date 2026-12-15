from __future__ import annotations

import asyncio
from uuid import uuid4

import pytest

from backend.analytics.chart_recommender import ChartRecommender
from backend.api.routes.query import DeterministicSummarizer
from backend.core.contracts import (
    ColumnMeta,
    DataAccessScope,
    LinkedContext,
    QueryExecutionResult,
    QueryRequest,
    QueryStatus,
    TableMeta,
    UserContext,
    UserRole,
)
from backend.sql_agent.llm_provider import LLMDecision
from backend.sql_agent.pipeline import SQLAgentPipeline
from backend.sql_agent.validator import SQLValidator


def make_scope() -> DataAccessScope:
    return DataAccessScope(
        tenant_id=uuid4(),
        allowed_schemas=["public"],
        allowed_tables=["satislar", "musteriler"],
        blocked_columns={"musteriler": ["tc_no", "telefon"]},
        max_rows=500,
        timeout_ms=5000,
    )


def make_user(scope: DataAccessScope | None = None) -> UserContext:
    return UserContext(
        user_id=uuid4(),
        email="analist@sirket.com",
        role=UserRole.ANALYST,
        scope=scope or make_scope(),
    )


class FakeExplain:
    def __init__(self, cost: float | None = 120.0, error: str | None = None) -> None:
        self.cost = cost
        self.error = error

    async def explain_cost(
        self, sql: str, scope: DataAccessScope
    ) -> tuple[float | None, str | None]:
        return self.cost, self.error


class FakeLinker:
    async def link(self, connection_id, question, scope) -> LinkedContext:
        return LinkedContext(
            tables=[
                TableMeta(
                    name="satislar",
                    columns=[
                        ColumnMeta(name="ay", data_type="date"),
                        ColumnMeta(name="tutar", data_type="numeric"),
                    ],
                )
            ]
        )


class SequenceLLM:
    def __init__(self, decisions: list[LLMDecision]) -> None:
        self._decisions = list(decisions)
        self.calls = 0

    async def generate_decision(self, system_prompt: str, user_prompt: str) -> LLMDecision:
        self.calls += 1
        return self._decisions.pop(0)


class FakeExecutor:
    async def execute(self, connection_id, sql, scope) -> QueryExecutionResult:
        return QueryExecutionResult(
            columns=["ay", "tutar"],
            column_types={"ay": "date", "tutar": "numeric"},
            rows=[
                {"ay": "2026-01-01", "tutar": 12000.0},
                {"ay": "2026-02-01", "tutar": 18500.0},
            ],
            row_count=2,
            truncated=False,
            execution_ms=14,
        )


def test_valid_cte_and_join_passes_and_enforces_limit() -> None:
    scope = make_scope()
    validator = SQLValidator(explain_port=FakeExplain(cost=85.0))
    sql = """
        WITH aylik AS (
            SELECT m.sehir, SUM(s.tutar) AS toplam
            FROM satislar s
            JOIN musteriler m ON m.id = s.musteri_id
            GROUP BY m.sehir
        )
        SELECT sehir, toplam FROM aylik ORDER BY toplam DESC
    """
    res = asyncio.run(validator.validate(sql, scope))

    assert res.is_valid is True
    assert res.normalized_sql is not None
    assert "LIMIT 500" in res.normalized_sql
    assert set(res.tables_referenced) == {"satislar", "musteriler"}


def test_excessive_limit_is_clamped_and_small_limit_is_preserved() -> None:
    scope = make_scope()
    validator = SQLValidator()

    high = asyncio.run(validator.validate("SELECT tutar FROM satislar LIMIT 99999", scope))
    low = asyncio.run(validator.validate("SELECT tutar FROM satislar LIMIT 10", scope))

    assert high.is_valid and "LIMIT 500" in (high.normalized_sql or "")
    assert low.is_valid and "LIMIT 10" in (low.normalized_sql or "")


@pytest.mark.parametrize(
    ("sql", "expected_code"),
    [
        ("SELECT 1 FROM satislar; DROP TABLE satislar;", "MULTI_STATEMENT"),
        ("DELETE FROM satislar WHERE id = 1", "FORBIDDEN_STATEMENT"),
        ("UPDATE satislar SET tutar = 0", "FORBIDDEN_STATEMENT"),
        ("INSERT INTO satislar VALUES (1, 100)", "FORBIDDEN_STATEMENT"),
        ("TRUNCATE TABLE satislar", "FORBIDDEN_STATEMENT"),
        ("COPY satislar TO '/tmp/dump.csv'", "FORBIDDEN_STATEMENT"),
        (
            "WITH sil AS (DELETE FROM satislar RETURNING *) SELECT * FROM sil",
            "FORBIDDEN_STATEMENT",
        ),
        ("SELECT pg_sleep(10) FROM satislar", "FORBIDDEN_FUNCTION"),
        ("SELECT pg_read_file('/etc/passwd')", "FORBIDDEN_FUNCTION"),
        ("SELECT * FROM dblink('dbname=prod', 'SELECT 1') AS t(a int)", "FORBIDDEN_FUNCTION"),
        ("SELECT set_config('app.tenant_id', '0000', true)", "FORBIDDEN_FUNCTION"),
    ],
)
def test_dangerous_sql_is_hard_rejected(sql: str, expected_code: str) -> None:
    validator = SQLValidator()
    res = asyncio.run(validator.validate(sql, make_scope()))

    assert res.is_valid is False
    assert any(i.code == expected_code for i in res.issues)
    assert validator.is_hard_security_rejection(res) is True


def test_unauthorized_schema_and_table_rejected() -> None:
    validator = SQLValidator()
    scope = make_scope()

    bad_schema = asyncio.run(validator.validate("SELECT * FROM pg_catalog.pg_shadow", scope))
    bad_table = asyncio.run(validator.validate("SELECT id FROM maaslar", scope))

    assert not bad_schema.is_valid
    assert any(i.code == "UNAUTHORIZED_SCHEMA" for i in bad_schema.issues)
    assert not bad_table.is_valid
    assert any(i.code == "UNAUTHORIZED_TABLE" for i in bad_table.issues)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT tc_no FROM musteriler",
        "SELECT m.telefon FROM musteriler AS m",
        "SELECT m.ad, tc_no FROM satislar s JOIN musteriler m ON m.id = s.musteri_id",
    ],
)
def test_blocked_column_access_rejected(sql: str) -> None:
    validator = SQLValidator()
    res = asyncio.run(validator.validate(sql, make_scope()))

    assert res.is_valid is False
    assert any(i.code == "BLOCKED_COLUMN" for i in res.issues)
    assert validator.is_hard_security_rejection(res) is True


def test_select_star_blocked_only_on_restricted_table() -> None:
    validator = SQLValidator()
    scope = make_scope()

    restricted = asyncio.run(validator.validate("SELECT * FROM musteriler", scope))
    assert not restricted.is_valid
    assert any(i.code == "SELECT_STAR_ON_RESTRICTED_TABLE" for i in restricted.issues)

    unrestricted = asyncio.run(validator.validate("SELECT * FROM satislar", scope))
    assert unrestricted.is_valid is True


def test_explain_error_and_cost_limit_are_retryable() -> None:
    scope = make_scope()

    err_val = SQLValidator(explain_port=FakeExplain(error='column "x" does not exist'))
    r1 = asyncio.run(err_val.validate("SELECT x FROM satislar", scope))
    assert not r1.is_valid
    assert any(i.code == "EXPLAIN_ERROR" for i in r1.issues)
    assert err_val.is_hard_security_rejection(r1) is False

    cost_val = SQLValidator(explain_port=FakeExplain(cost=250_000.0), max_estimated_cost=100_000.0)
    r2 = asyncio.run(cost_val.validate("SELECT tutar FROM satislar", scope))
    assert not r2.is_valid
    assert any(i.code == "COST_LIMIT_EXCEEDED" for i in r2.issues)
    assert cost_val.is_hard_security_rejection(r2) is False


def test_pipeline_never_retries_on_hard_security_violation() -> None:
    llm = SequenceLLM([
        LLMDecision(action="sql", sql="DELETE FROM satislar"),
        LLMDecision(action="sql", sql="SELECT ay, tutar FROM satislar"),
    ])
    pipeline = SQLAgentPipeline(
        linker=FakeLinker(),
        llm=llm,
        validator=SQLValidator(),
        executor=FakeExecutor(),
        chart_recommender=ChartRecommender(),
        summarizer=DeterministicSummarizer(),
        max_retries=2,
    )
    resp = asyncio.run(
        pipeline.run(QueryRequest(connection_id=uuid4(), question="tüm satışları sil"), make_user())
    )

    assert resp.status == QueryStatus.REJECTED
    assert resp.retries_used == 0
    assert llm.calls == 1


def test_pipeline_self_heals_on_explain_error_and_returns_chart() -> None:
    class FlakyExplain:
        def __init__(self) -> None:
            self.calls = 0

        async def explain_cost(self, sql: str, scope: DataAccessScope):
            self.calls += 1
            if self.calls == 1:
                return None, 'column "yanlis_tutar" does not exist'
            return 42.0, None

    llm = SequenceLLM([
        LLMDecision(action="sql", sql="SELECT ay, yanlis_tutar FROM satislar"),
        LLMDecision(action="sql", sql="SELECT ay, tutar FROM satislar", explanation="Aylık satış tutarları"),
    ])
    pipeline = SQLAgentPipeline(
        linker=FakeLinker(),
        llm=llm,
        validator=SQLValidator(explain_port=FlakyExplain()),
        executor=FakeExecutor(),
        chart_recommender=ChartRecommender(),
        summarizer=DeterministicSummarizer(),
        max_retries=2,
    )
    resp = asyncio.run(
        pipeline.run(QueryRequest(connection_id=uuid4(), question="Aylık satış tutarı"), make_user())
    )

    assert resp.status == QueryStatus.COMPLETED
    assert resp.retries_used == 1
    assert llm.calls == 2
    assert resp.data is not None and resp.data.row_count == 2
    assert resp.chart is not None and resp.chart.chart_type.value == "line"
