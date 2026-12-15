from __future__ import annotations

from typing import Protocol

import sqlglot
from sqlglot import exp

from backend.core.contracts import (
    DataAccessScope,
    ValidationIssue,
    ValidationResult,
)

FORBIDDEN_NODES = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Drop,
    exp.Alter,
    exp.Create,
    exp.Command,
    exp.Copy,
    exp.Grant,
    exp.Revoke,
    exp.Merge,
    exp.Set,
    exp.Transaction,
    exp.Commit,
    exp.Rollback,
    exp.TruncateTable,
)

FORBIDDEN_FUNCTIONS = frozenset({
    "pg_sleep",
    "pg_read_file",
    "pg_read_binary_file",
    "pg_ls_dir",
    "pg_stat_file",
    "pg_terminate_backend",
    "pg_cancel_backend",
    "pg_reload_conf",
    "set_config",
    "lo_import",
    "lo_export",
    "dblink",
    "dblink_exec",
    "dblink_connect",
    "query_to_xml",
})

HARD_SECURITY_CODES = frozenset({
    "MULTI_STATEMENT",
    "FORBIDDEN_STATEMENT",
    "FORBIDDEN_FUNCTION",
    "UNAUTHORIZED_SCHEMA",
    "UNAUTHORIZED_TABLE",
    "BLOCKED_COLUMN",
    "SELECT_STAR_ON_RESTRICTED_TABLE",
})


class ExplainPort(Protocol):
    async def explain_cost(
        self,
        sql: str,
        scope: DataAccessScope,
    ) -> tuple[float | None, str | None]: ...


class SQLValidator:
    def __init__(
        self,
        explain_port: ExplainPort | None = None,
        max_estimated_cost: float = 100_000.0,
    ) -> None:
        self._explain = explain_port
        self._max_cost = max_estimated_cost

    async def validate(
        self,
        raw_sql: str,
        scope: DataAccessScope,
    ) -> ValidationResult:
        issues: list[ValidationIssue] = []

        try:
            statements = sqlglot.parse(raw_sql, read="postgres")
        except sqlglot.errors.ParseError as exc:
            return ValidationResult(
                is_valid=False,
                issues=[ValidationIssue(code="SYNTAX_ERROR", message=str(exc))],
            )

        statements = [s for s in statements if s is not None]
        if len(statements) != 1:
            return ValidationResult(
                is_valid=False,
                issues=[ValidationIssue(
                    code="MULTI_STATEMENT",
                    message="Yalnızca tek bir SELECT sorgusu çalıştırılabilir.",
                )],
            )

        tree = statements[0]

        if not isinstance(tree, (exp.Select, exp.Union)):
            issues.append(ValidationIssue(
                code="FORBIDDEN_STATEMENT",
                message="Yalnızca SELECT sorgularına izin verilir.",
            ))
        for bad in tree.find_all(*FORBIDDEN_NODES):
            issues.append(ValidationIssue(
                code="FORBIDDEN_STATEMENT",
                message=f"Yasaklı SQL ifadesi tespit edildi: {bad.key.upper()}",
            ))

        for func in tree.find_all(exp.Anonymous, exp.Func):
            fname = (func.name or func.sql_name() or "").lower()
            if fname in FORBIDDEN_FUNCTIONS:
                issues.append(ValidationIssue(
                    code="FORBIDDEN_FUNCTION",
                    message=f"Yasaklı veritabanı fonksiyonu: {fname}",
                ))

        cte_names = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}

        allowed_schemas = {s.lower() for s in scope.allowed_schemas}
        allowed_tables = (
            {t.lower() for t in scope.allowed_tables}
            if scope.allowed_tables is not None
            else None
        )

        referenced_tables: list[str] = []
        alias_to_table: dict[str, str] = {}

        for tbl in tree.find_all(exp.Table):
            tname = tbl.name.lower()
            if not tname or tname in cte_names:
                continue

            schema = (tbl.db or "public").lower()
            if schema not in allowed_schemas:
                issues.append(ValidationIssue(
                    code="UNAUTHORIZED_SCHEMA",
                    message=f"Şemaya erişim yetkiniz yok: {schema}",
                ))
            if allowed_tables is not None and tname not in allowed_tables:
                issues.append(ValidationIssue(
                    code="UNAUTHORIZED_TABLE",
                    message=f"Tabloya erişim yetkiniz yok: {tname}",
                ))

            referenced_tables.append(tname)
            alias = (tbl.alias or tname).lower()
            alias_to_table[alias] = tname

        blocked_map = {
            t.lower(): {c.lower() for c in cols}
            for t, cols in scope.blocked_columns.items()
        }
        restricted_tables_used = [t for t in referenced_tables if t in blocked_map]

        if restricted_tables_used:
            for _ in tree.find_all(exp.Star):
                issues.append(ValidationIssue(
                    code="SELECT_STAR_ON_RESTRICTED_TABLE",
                    message=(
                        "Hassas sütun kısıtı olan tablolarda SELECT * kullanılamaz; "
                        "izinli sütunları açıkça yazın."
                    ),
                ))
                break

            all_blocked_cols = {
                col for t in restricted_tables_used for col in blocked_map[t]
            }
            for col in tree.find_all(exp.Column):
                cname = col.name.lower()
                tref = alias_to_table.get(col.table.lower()) if col.table else None
                if tref and cname in blocked_map.get(tref, set()):
                    issues.append(ValidationIssue(
                        code="BLOCKED_COLUMN",
                        message=f"Yetkisiz sütun erişimi: {tref}.{cname}",
                    ))
                elif not tref and cname in all_blocked_cols:
                    issues.append(ValidationIssue(
                        code="BLOCKED_COLUMN",
                        message=f"Yetkisiz sütun erişimi: {cname}",
                    ))

        if issues:
            return ValidationResult(
                is_valid=False,
                tables_referenced=sorted(set(referenced_tables)),
                issues=issues,
            )

        normalized_tree = self._enforce_limit(tree, scope.max_rows)
        normalized_sql = normalized_tree.sql(dialect="postgres")

        estimated_cost: float | None = None
        if self._explain is not None:
            estimated_cost, explain_err = await self._explain.explain_cost(
                normalized_sql, scope
            )
            if explain_err:
                return ValidationResult(
                    is_valid=False,
                    normalized_sql=normalized_sql,
                    tables_referenced=sorted(set(referenced_tables)),
                    issues=[ValidationIssue(code="EXPLAIN_ERROR", message=explain_err)],
                )
            if estimated_cost is not None and estimated_cost > self._max_cost:
                return ValidationResult(
                    is_valid=False,
                    normalized_sql=normalized_sql,
                    tables_referenced=sorted(set(referenced_tables)),
                    estimated_cost=estimated_cost,
                    issues=[ValidationIssue(
                        code="COST_LIMIT_EXCEEDED",
                        message=(
                            f"Sorgu tahmini maliyeti ({estimated_cost:.0f}) "
                            f"üst sınırı ({self._max_cost:.0f}) aşıyor. Filtre ekleyin."
                        ),
                    )],
                )

        return ValidationResult(
            is_valid=True,
            normalized_sql=normalized_sql,
            tables_referenced=sorted(set(referenced_tables)),
            estimated_cost=estimated_cost,
        )

    @staticmethod
    def is_hard_security_rejection(result: ValidationResult) -> bool:
        return any(i.code in HARD_SECURITY_CODES for i in result.issues)

    @staticmethod
    def _enforce_limit(tree: exp.Expression, max_rows: int) -> exp.Expression:
        existing_limit = tree.args.get("limit")
        if existing_limit and isinstance(existing_limit.expression, exp.Literal):
            try:
                val = int(existing_limit.expression.this)
                if val <= max_rows:
                    return tree
            except ValueError:
                pass
        return tree.limit(max_rows)
