from __future__ import annotations

import time
from datetime import datetime, timezone
from uuid import UUID

from backend.connections.pg_pool import PostgresPoolManager
from backend.core.contracts import (
    ColumnMeta,
    ForeignKeyEdge,
    SchemaSnapshot,
    TableMeta,
)

_TABLES_SQL = """
SELECT
    n.nspname AS schema_name,
    c.relname AS table_name,
    obj_description(c.oid, 'pg_class') AS description,
    GREATEST(c.reltuples::bigint, 0) AS row_estimate
FROM pg_catalog.pg_class c
JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
WHERE c.relkind IN ('r', 'p', 'v', 'm')
  AND n.nspname NOT IN ('pg_catalog', 'information_schema')
  AND n.nspname NOT LIKE 'pg_toast%%'
ORDER BY n.nspname, c.relname;
"""

_COLUMNS_SQL = """
WITH pk_cols AS (
    SELECT
        kcu.table_schema,
        kcu.table_name,
        kcu.column_name
    FROM information_schema.table_constraints tc
    JOIN information_schema.key_column_usage kcu
      ON tc.constraint_name = kcu.constraint_name
     AND tc.table_schema = kcu.table_schema
    WHERE tc.constraint_type = 'PRIMARY KEY'
)
SELECT
    n.nspname AS schema_name,
    c.relname AS table_name,
    a.attname AS column_name,
    pg_catalog.format_type(a.atttypid, a.atttypmod) AS data_type,
    NOT a.attnotnull AS nullable,
    (pk.column_name IS NOT NULL) AS is_pk,
    col_description(c.oid, a.attnum) AS description
FROM pg_catalog.pg_attribute a
JOIN pg_catalog.pg_class c ON c.oid = a.attrelid
JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
LEFT JOIN pk_cols pk
  ON pk.table_schema = n.nspname
 AND pk.table_name = c.relname
 AND pk.column_name = a.attname
WHERE a.attnum > 0
  AND NOT a.attisdropped
  AND c.relkind IN ('r', 'p', 'v', 'm')
  AND n.nspname NOT IN ('pg_catalog', 'information_schema')
  AND n.nspname NOT LIKE 'pg_toast%%'
ORDER BY n.nspname, c.relname, a.attnum;
"""

_FKS_SQL = """
SELECT
    tc.table_name AS from_table,
    kcu.column_name AS from_column,
    ccu.table_name AS to_table,
    ccu.column_name AS to_column
FROM information_schema.table_constraints tc
JOIN information_schema.key_column_usage kcu
  ON tc.constraint_name = kcu.constraint_name
 AND tc.table_schema = kcu.table_schema
JOIN information_schema.constraint_column_usage ccu
  ON ccu.constraint_name = tc.constraint_name
 AND ccu.table_schema = tc.table_schema
WHERE tc.constraint_type = 'FOREIGN KEY'
  AND tc.table_schema NOT IN ('pg_catalog', 'information_schema');
"""


class SchemaIntrospector:
    def __init__(
        self,
        pool_manager: PostgresPoolManager,
        cache_ttl_seconds: int = 300,
    ) -> None:
        self._pool_manager = pool_manager
        self._ttl = cache_ttl_seconds
        self._cache: dict[UUID, tuple[float, SchemaSnapshot]] = {}

    def invalidate(self, connection_id: UUID) -> None:
        self._cache.pop(connection_id, None)

    async def get_schema(
        self,
        connection_id: UUID,
        force_refresh: bool = False,
    ) -> SchemaSnapshot:
        now = time.monotonic()
        cached = self._cache.get(connection_id)
        if not force_refresh and cached and (now - cached[0]) < self._ttl:
            return cached[1]

        pool = await self._pool_manager.get_pool(connection_id)
        async with pool.connection() as conn:
            async with conn.transaction():
                async with conn.cursor() as cur:
                    await cur.execute("SET TRANSACTION READ ONLY")
                    await cur.execute("SET LOCAL statement_timeout = '5000ms'")

                    await cur.execute(_TABLES_SQL)
                    table_rows = await cur.fetchall()

                    await cur.execute(_COLUMNS_SQL)
                    col_rows = await cur.fetchall()

                    await cur.execute(_FKS_SQL)
                    fk_rows = await cur.fetchall()

        tables_map: dict[tuple[str, str], TableMeta] = {}
        for r in table_rows:
            key = (r["schema_name"], r["table_name"])
            tables_map[key] = TableMeta(
                schema_name=r["schema_name"],
                name=r["table_name"],
                description=r["description"],
                row_estimate=r["row_estimate"],
                columns=[],
            )

        for c in col_rows:
            key = (c["schema_name"], c["table_name"])
            tbl = tables_map.get(key)
            if tbl is None:
                continue
            tbl.columns.append(
                ColumnMeta(
                    name=c["column_name"],
                    data_type=c["data_type"],
                    nullable=bool(c["nullable"]),
                    is_pk=bool(c["is_pk"]),
                    description=c["description"],
                )
            )

        fks = [
            ForeignKeyEdge(
                from_table=r["from_table"],
                from_column=r["from_column"],
                to_table=r["to_table"],
                to_column=r["to_column"],
            )
            for r in fk_rows
        ]

        snapshot = SchemaSnapshot(
            connection_id=connection_id,
            captured_at=datetime.now(timezone.utc),
            tables=list(tables_map.values()),
            foreign_keys=fks,
        )
        self._cache[connection_id] = (now, snapshot)
        return snapshot
