from __future__ import annotations

import re
from typing import Protocol
from uuid import UUID

from backend.core.contracts import (
    DataAccessScope,
    ForeignKeyEdge,
    LinkedContext,
    MetricDefinition,
    SchemaSnapshot,
    TableMeta,
    VerifiedExample,
)
from backend.semantic.join_graph import JoinGraph

_TR_FOLD = str.maketrans({
    "ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u",
})
_STOPWORDS = frozenset({
    "ve", "veya", "ile", "icin", "gibi", "olan", "en", "cok", "az",
    "ne", "kac", "hangi", "hangileri", "listele", "goster", "getir",
    "bana", "bir", "bu", "su", "o", "de", "da", "mi", "mu", "son",
})


def normalize_tr(text: str) -> str:
    lowered = text.replace("İ", "i").replace("I", "ı").lower()
    return lowered.translate(_TR_FOLD)


def tokenize_tr(text: str) -> list[str]:
    norm = normalize_tr(text)
    raw = re.findall(r"[a-z0-9]+", norm.replace("_", " "))
    return [t for t in raw if len(t) >= 2 and t not in _STOPWORDS]


def _trigrams(token: str) -> set[str]:
    if len(token) < 3:
        return {token}
    return {token[i : i + 3] for i in range(len(token) - 2)}


def _token_similarity(q_tok: str, target_tok: str) -> float:
    if q_tok == target_tok:
        return 1.0
    shorter, longer = (
        (q_tok, target_tok) if len(q_tok) <= len(target_tok) else (target_tok, q_tok)
    )
    if len(shorter) >= 4 and longer.startswith(shorter):
        return 0.85
    g1, g2 = _trigrams(q_tok), _trigrams(target_tok)
    union = len(g1 | g2)
    return (len(g1 & g2) / union) if union else 0.0


class SchemaProviderPort(Protocol):
    async def get_schema(self, connection_id: UUID) -> SchemaSnapshot: ...


class SemanticCatalogPort(Protocol):
    async def list_metrics(self, connection_id: UUID) -> list[MetricDefinition]: ...
    async def list_examples(self, connection_id: UUID) -> list[VerifiedExample]: ...
    async def get_synonyms(self, connection_id: UUID) -> dict[str, str]: ...


class InMemorySemanticCatalog:
    async def list_metrics(self, connection_id: UUID) -> list[MetricDefinition]:
        return []

    async def list_examples(self, connection_id: UUID) -> list[VerifiedExample]:
        return []

    async def get_synonyms(self, connection_id: UUID) -> dict[str, str]:
        return {}


class SchemaLinker:
    def __init__(
        self,
        schema_provider: SchemaProviderPort,
        catalog: SemanticCatalogPort,
        max_tables: int = 8,
        small_schema_threshold: int = 12,
    ) -> None:
        self._schema_provider = schema_provider
        self._catalog = catalog
        self._max_tables = max_tables
        self._small_schema_threshold = small_schema_threshold

    async def link(
        self,
        connection_id: UUID,
        question: str,
        scope: DataAccessScope,
    ) -> LinkedContext:
        snapshot = await self._schema_provider.get_schema(connection_id)
        authorized_tables, authorized_fks = self._apply_scope(snapshot, scope)

        if not authorized_tables:
            return LinkedContext(tables=[])

        all_metrics = await self._catalog.list_metrics(connection_id)
        all_examples = await self._catalog.list_examples(connection_id)
        synonyms = await self._catalog.get_synonyms(connection_id)

        q_norm = normalize_tr(question)
        q_tokens = tokenize_tr(question)

        matched_synonyms: dict[str, str] = {}
        expanded_tokens = list(q_tokens)
        for src, dst in synonyms.items():
            src_norm = normalize_tr(src)
            if src_norm and src_norm in q_norm:
                matched_synonyms[src] = dst
                expanded_tokens.extend(tokenize_tr(dst))

        matched_metrics = self._match_metrics(q_norm, expanded_tokens, all_metrics)
        for m in matched_metrics:
            expanded_tokens.extend(tokenize_tr(m.sql_expression))
            for f in m.default_filters:
                expanded_tokens.extend(tokenize_tr(f))

        allowed_table_names = {t.name.lower() for t in authorized_tables}
        matched_examples = self._match_examples(
            expanded_tokens, all_examples, allowed_table_names, top_k=4
        )

        if len(authorized_tables) <= self._small_schema_threshold:
            selected_tables = authorized_tables
            selected_fks = authorized_fks
        else:
            scores = self._score_tables(
                authorized_tables, expanded_tokens, matched_examples
            )
            ranked = sorted(
                authorized_tables,
                key=lambda t: scores.get(t.name.lower(), 0.0),
                reverse=True,
            )
            top_names = [t.name.lower() for t in ranked[: self._max_tables]]

            graph = JoinGraph(authorized_fks)
            connected_names, selected_fks = graph.connect_tables(top_names)
            table_map = {t.name.lower(): t for t in authorized_tables}
            selected_tables = [
                table_map[name] for name in connected_names if name in table_map
            ]

        return LinkedContext(
            tables=selected_tables,
            join_paths=selected_fks,
            metrics=matched_metrics,
            examples=matched_examples,
            synonyms_matched=matched_synonyms,
        )

    @staticmethod
    def _apply_scope(
        snapshot: SchemaSnapshot,
        scope: DataAccessScope,
    ) -> tuple[list[TableMeta], list[ForeignKeyEdge]]:
        allowed_schemas = {s.lower() for s in scope.allowed_schemas}
        allowed_tables = (
            {t.lower() for t in scope.allowed_tables}
            if scope.allowed_tables is not None
            else None
        )
        blocked_cols = {
            t.lower(): {c.lower() for c in cols}
            for t, cols in scope.blocked_columns.items()
        }

        clean_tables: list[TableMeta] = []
        valid_names: set[str] = set()

        for tbl in snapshot.tables:
            if tbl.schema_name.lower() not in allowed_schemas:
                continue
            tname = tbl.name.lower()
            if allowed_tables is not None and tname not in allowed_tables:
                continue

            table_blocked = blocked_cols.get(tname, set())
            visible_cols = [
                c for c in tbl.columns if c.name.lower() not in table_blocked
            ]
            clean_tables.append(tbl.model_copy(update={"columns": visible_cols}))
            valid_names.add(tname)

        clean_fks = [
            fk for fk in snapshot.foreign_keys
            if fk.from_table.lower() in valid_names
            and fk.to_table.lower() in valid_names
        ]
        return clean_tables, clean_fks

    @staticmethod
    def _match_metrics(
        q_norm: str,
        q_tokens: list[str],
        metrics: list[MetricDefinition],
    ) -> list[MetricDefinition]:
        matched: list[MetricDefinition] = []
        for m in metrics:
            terms = [m.name, *m.aliases]
            hit = False
            for term in terms:
                t_norm = normalize_tr(term)
                if t_norm and t_norm in q_norm:
                    hit = True
                    break
                term_tokens = tokenize_tr(term)
                if term_tokens and all(
                    any(_token_similarity(qt, tt) >= 0.75 for qt in q_tokens)
                    for tt in term_tokens
                ):
                    hit = True
                    break
            if hit:
                matched.append(m)
        return matched

    @staticmethod
    def _match_examples(
        q_tokens: list[str],
        examples: list[VerifiedExample],
        allowed_table_names: set[str],
        top_k: int = 4,
    ) -> list[VerifiedExample]:
        scored: list[tuple[float, VerifiedExample]] = []
        for ex in examples:
            if any(t.lower() not in allowed_table_names for t in ex.tables_used):
                continue
            ex_tokens = tokenize_tr(ex.question)
            if not ex_tokens or not q_tokens:
                continue
            score = sum(
                max(_token_similarity(qt, et) for et in ex_tokens)
                for qt in q_tokens
            ) / len(q_tokens)
            if score >= 0.35:
                scored.append((score, ex))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [ex for _, ex in scored[:top_k]]

    @staticmethod
    def _score_tables(
        tables: list[TableMeta],
        q_tokens: list[str],
        matched_examples: list[VerifiedExample],
    ) -> dict[str, float]:
        example_boost: set[str] = {
            t.lower() for ex in matched_examples for t in ex.tables_used
        }
        scores: dict[str, float] = {}

        for tbl in tables:
            tname = tbl.name.lower()
            score = 0.0

            table_tokens = tokenize_tr(f"{tbl.name} {tbl.description or ''}")
            for qt in q_tokens:
                best = max((_token_similarity(qt, tt) for tt in table_tokens), default=0.0)
                if best >= 0.55:
                    score += best * 3.0

            for col in tbl.columns:
                col_tokens = tokenize_tr(
                    f"{col.name} {col.description or ''} {' '.join(col.sample_values[:3])}"
                )
                for qt in q_tokens:
                    best = max((_token_similarity(qt, ct) for ct in col_tokens), default=0.0)
                    if best >= 0.65:
                        score += best * 1.5

            if tname in example_boost:
                score += 2.5

            scores[tname] = score

        return scores
