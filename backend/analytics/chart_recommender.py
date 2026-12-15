from __future__ import annotations

import re
from typing import Literal

from backend.core.contracts import ChartSpec, ChartType, QueryExecutionResult

_CURRENCY_HINTS = (
    "tutar", "ciro", "gelir", "maliyet", "fiyat", "ucret", "ücret",
    "kar", "kâr", "satis_tutari", "bakiye", "odeme", "ödeme", "maas", "maaş",
    "amount", "revenue", "price", "cost", "total_sales",
)
_PERCENT_HINTS = (
    "oran", "yuzde", "yüzde", "marj", "pay", "degisim", "değişim",
    "rate", "ratio", "pct", "percent", "share",
)
_PIE_QUESTION_HINTS = ("dağılım", "dagilim", "payı", "payi", "oranı", "orani", "yüzde", "yuzde")
_DATE_NAME_HINTS = ("tarih", "ay", "yil", "yıl", "gun", "gün", "hafta", "donem", "dönem", "date", "month", "year")


def _infer_value_format(
    col_name: str,
    col_type: str,
) -> Literal["number", "currency", "percent", "date", "text"]:
    if col_type == "date":
        return "date"
    if col_type != "numeric":
        return "text"
    lowered = col_name.lower()
    if any(h in lowered for h in _PERCENT_HINTS):
        return "percent"
    if any(h in lowered for h in _CURRENCY_HINTS):
        return "currency"
    return "number"


def _make_title(question: str) -> str:
    cleaned = re.sub(r"\s+", " ", question).strip().rstrip("?").strip()
    if len(cleaned) <= 70:
        return cleaned[:1].upper() + cleaned[1:] if cleaned else "Sorgu Sonucu"
    return cleaned[:67].rstrip() + "..."


def _is_time_column(name: str, col_type: str, sample_value: object) -> bool:
    if col_type == "date":
        return True
    lowered = name.lower()
    if any(h == lowered or lowered.endswith(f"_{h}") for h in _DATE_NAME_HINTS):
        return True
    if isinstance(sample_value, str) and re.match(r"^\d{4}[-/](?:\d{2}|Q[1-4])", sample_value):
        return True
    return False


class ChartRecommender:
    def recommend(
        self,
        question: str,
        result: QueryExecutionResult,
        preferred: ChartType | None = None,
    ) -> ChartSpec:
        title = _make_title(question)
        if result.row_count == 0 or not result.columns:
            return ChartSpec(chart_type=ChartType.TABLE, title=title)

        first_row = result.rows[0]
        numeric_cols = [c for c in result.columns if result.column_types.get(c) == "numeric"]
        time_cols = [
            c for c in result.columns
            if c not in numeric_cols
            and _is_time_column(c, result.column_types.get(c, "text"), first_row.get(c))
        ]
        cat_cols = [
            c for c in result.columns
            if c not in numeric_cols and c not in time_cols
        ]

        if preferred == ChartType.TABLE:
            return ChartSpec(chart_type=ChartType.TABLE, title=title)
        if preferred is not None:
            forced = self._try_preferred(preferred, title, result, numeric_cols, time_cols, cat_cols)
            if forced is not None:
                return forced

        if result.row_count == 1 and len(numeric_cols) == 1 and len(result.columns) <= 2:
            y = numeric_cols[0]
            return ChartSpec(
                chart_type=ChartType.KPI,
                title=title,
                x_field=cat_cols[0] if cat_cols else None,
                y_fields=[y],
                value_format=_infer_value_format(y, "numeric"),
            )

        if time_cols and numeric_cols and result.row_count >= 2:
            x = time_cols[0]
            y_list = numeric_cols[:3]
            series = cat_cols[0] if len(cat_cols) == 1 and len(numeric_cols) == 1 else None
            return ChartSpec(
                chart_type=ChartType.LINE,
                title=title,
                x_field=x,
                y_fields=y_list,
                series_field=series,
                value_format=_infer_value_format(y_list[0], "numeric"),
            )

        if cat_cols and numeric_cols:
            x = cat_cols[0]
            y_list = numeric_cols[:3]
            fmt = _infer_value_format(y_list[0], "numeric")

            q_lower = question.lower()
            if (
                len(cat_cols) == 1
                and len(numeric_cols) == 1
                and 2 <= result.row_count <= 7
                and any(h in q_lower for h in _PIE_QUESTION_HINTS)
                and all((r.get(y_list[0]) or 0) >= 0 for r in result.rows)
            ):
                return ChartSpec(
                    chart_type=ChartType.PIE,
                    title=title,
                    x_field=x,
                    y_fields=y_list,
                    value_format=fmt,
                )

            if result.row_count <= 30:
                series = cat_cols[1] if len(cat_cols) >= 2 and len(numeric_cols) == 1 else None
                return ChartSpec(
                    chart_type=ChartType.BAR,
                    title=title,
                    x_field=x,
                    y_fields=y_list,
                    series_field=series,
                    value_format=fmt,
                )

        if not cat_cols and not time_cols and len(numeric_cols) == 2 and result.row_count >= 5:
            return ChartSpec(
                chart_type=ChartType.SCATTER,
                title=title,
                x_field=numeric_cols[0],
                y_fields=[numeric_cols[1]],
                value_format=_infer_value_format(numeric_cols[1], "numeric"),
            )

        return ChartSpec(chart_type=ChartType.TABLE, title=title)

    @staticmethod
    def _try_preferred(
        preferred: ChartType,
        title: str,
        result: QueryExecutionResult,
        numeric_cols: list[str],
        time_cols: list[str],
        cat_cols: list[str],
    ) -> ChartSpec | None:
        if not numeric_cols:
            return None
        dim_cols = time_cols + cat_cols
        fmt = _infer_value_format(numeric_cols[0], "numeric")

        if preferred == ChartType.KPI and result.row_count == 1:
            return ChartSpec(
                chart_type=ChartType.KPI,
                title=title,
                y_fields=[numeric_cols[0]],
                value_format=fmt,
            )
        if preferred in (ChartType.BAR, ChartType.LINE, ChartType.PIE) and dim_cols:
            y_fields = [numeric_cols[0]] if preferred == ChartType.PIE else numeric_cols[:3]
            return ChartSpec(
                chart_type=preferred,
                title=title,
                x_field=dim_cols[0],
                y_fields=y_fields,
                value_format=fmt,
            )
        if preferred == ChartType.SCATTER and len(numeric_cols) >= 2:
            return ChartSpec(
                chart_type=ChartType.SCATTER,
                title=title,
                x_field=numeric_cols[0],
                y_fields=[numeric_cols[1]],
                value_format=_infer_value_format(numeric_cols[1], "numeric"),
            )
        return None
