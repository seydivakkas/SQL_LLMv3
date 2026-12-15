from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from psycopg import AsyncConnection, Error as PsycopgError
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from backend.core.contracts import DataAccessScope, QueryExecutionResult
from backend.sql_agent.validator import ExplainPort

_NUMERIC_OIDS = frozenset({20, 21, 23, 700, 701, 1700})
_DATE_OIDS = frozenset({1082, 1114, 1184})
_BOOL_OIDS = frozenset({16})


def _serialize_value(val: Any) -> Any:
    if val is None:
        return None
    if isinstance(val, Decimal):
        return float(val)
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    if isinstance(val, UUID):
        return str(val)
    if isinstance(val, (bytes, bytearray, memoryview)):
        return "<binary>"
    return val


def _classify_oid(type_code: int) -> str:
    if type_code in _NUMERIC_OIDS:
        return "numeric"
    if type_code in _DATE_OIDS:
        return "date"
    if type_code in _BOOL_OIDS:
        return "boolean"
    return "text"


class _BoundExplainAdapter(ExplainPort):
    def __init__(self, manager: PostgresPoolManager, connection_id: UUID) -> None:
        self._manager = manager
        self._connection_id = connection_id

    async def explain_cost(
        self,
        sql: str,
        scope: DataAccessScope,
    ) -> tuple[float | None, str | None]:
        return await self._manager.explain_cost(self._connection_id, sql, scope)


class PostgresPoolManager:
    def __init__(
        self,
        dsn_resolver: Callable[[UUID], Awaitable[str]],
        min_size: int = 1,
        max_size: int = 8,
    ) -> None:
        self._dsn_resolver = dsn_resolver
        self._min_size = min_size
        self._max_size = max_size
        self._pools: dict[UUID, AsyncConnectionPool] = {}

    async def get_pool(self, connection_id: UUID) -> AsyncConnectionPool:
        pool = self._pools.get(connection_id)
        if pool is None:
            dsn = await self._dsn_resolver(connection_id)
            pool = AsyncConnectionPool(
                conninfo=dsn,
                min_size=self._min_size,
                max_size=self._max_size,
                open=False,
                kwargs={"autocommit": False, "row_factory": dict_row},
            )
            await pool.open()
            self._pools[connection_id] = pool
        return pool

    async def close_all(self) -> None:
        for pool in self._pools.values():
            await pool.close()
        self._pools.clear()

    def explain_adapter(self, connection_id: UUID) -> ExplainPort:
        return _BoundExplainAdapter(self, connection_id)

    @staticmethod
    async def _apply_security_context(
        conn: AsyncConnection[Any],
        scope: DataAccessScope,
    ) -> None:
        async with conn.cursor() as cur:
            await cur.execute("SET TRANSACTION READ ONLY")
            await cur.execute(
                "SELECT set_config('statement_timeout', %s, true)",
                (f"{scope.timeout_ms}ms",),
            )
            await cur.execute(
                "SELECT set_config('app.tenant_id', %s, true)",
                (str(scope.tenant_id),),
            )

    async def explain_cost(
        self,
        connection_id: UUID,
        sql: str,
        scope: DataAccessScope,
    ) -> tuple[float | None, str | None]:
        pool = await self.get_pool(connection_id)
        try:
            async with pool.connection() as conn:
                async with conn.transaction():
                    await self._apply_security_context(conn, scope)
                    async with conn.cursor() as cur:
                        await cur.execute(f"EXPLAIN (FORMAT JSON) {sql}")
                        row = await cur.fetchone()
                        if not row:
                            return None, None
                        plan_list = next(iter(row.values()))
                        total_cost = float(plan_list[0]["Plan"]["Total Cost"])
                        return total_cost, None
        except PsycopgError as exc:
            msg = str(exc).splitlines()[0]
            return None, msg

    async def execute(
        self,
        connection_id: UUID,
        sql: str,
        scope: DataAccessScope,
    ) -> QueryExecutionResult:
        started = time.perf_counter()
        pool = await self.get_pool(connection_id)

        async with pool.connection() as conn:
            async with conn.transaction():
                await self._apply_security_context(conn, scope)
                async with conn.cursor() as cur:
                    await cur.execute(sql)
                    description = cur.description or []
                    columns = [col.name for col in description]
                    column_types = {
                        col.name: _classify_oid(col.type_code)
                        for col in description
                    }

                    raw_rows = await cur.fetchmany(scope.max_rows + 1)
                    truncated = len(raw_rows) > scope.max_rows
                    if truncated:
                        raw_rows = raw_rows[: scope.max_rows]

                    rows = [
                        {k: _serialize_value(v) for k, v in r.items()}
                        for r in raw_rows
                    ]

        elapsed_ms = int((time.perf_counter() - started) * 1000)
        return QueryExecutionResult(
            columns=columns,
            column_types=column_types,
            rows=rows,
            row_count=len(rows),
            truncated=truncated,
            execution_ms=elapsed_ms,
        )
