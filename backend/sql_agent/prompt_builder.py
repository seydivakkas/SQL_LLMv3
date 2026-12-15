from __future__ import annotations

from datetime import date

from backend.core.contracts import (
    ConversationTurn,
    LinkedContext,
    TableMeta,
)

SYSTEM_PROMPT = """Sen kurumsal bir PostgreSQL 16 Text-to-SQL mühendisisin.
Görevin: Kullanıcının Türkçe sorusunu verilen şema, JOIN yolları ve onaylı KPI kurallarına göre TEK BİR salt-okunur PostgreSQL SELECT sorgusuna çevirmek.

KURALLAR:
1. Yalnızca verilen tablo ve sütunları kullan; asla tablo veya sütun uydurma.
2. Yalnızca tek bir SELECT (veya WITH ... SELECT) sorgusu üret. DDL/DML yasaktır.
3. Onaylı KPI/metrik tanımı varsa mutlaka onun SQL ifadesini ve varsayılan filtrelerini kullan.
4. Tarih filtrelerinde bugünün tarihini baz al.
5. Soru gerçekten iki farklı iş anlamına geliyorsa (örn. Brüt vs Net Ciro) tahmin etmek yerine 'clarify' dön.
6. Yanıtın YALNIZCA geçerli bir JSON objesi olsun:
   - SQL için: {"action": "sql", "sql": "SELECT ...", "explanation": "Kısa Türkçe açıklama"}
   - Netleştirme için: {"action": "clarify", "clarification": {"question": "...", "options": ["...", "..."]}}
"""


def _format_table_ddl(table: TableMeta) -> str:
    cols = []
    for c in table.columns:
        pk = " PK" if c.is_pk else ""
        desc = f" -- {c.description}" if c.description else ""
        samples = f" örnek={c.sample_values[:3]}" if c.sample_values else ""
        cols.append(f"  {c.name} {c.data_type}{pk}{desc}{samples}")
    header = f"TABLE {table.schema_name}.{table.name}"
    if table.description:
        header += f" -- {table.description}"
    return f"{header} (\n" + ",\n".join(cols) + "\n);"


def build_user_prompt(
    question: str,
    context: LinkedContext,
    history: list[ConversationTurn] | None = None,
    clarification_choice: str | None = None,
    today: date | None = None,
) -> str:
    ref_date = (today or date.today()).isoformat()
    parts: list[str] = [f"Bugünün tarihi: {ref_date}"]

    ddl_block = "\n\n".join(_format_table_ddl(t) for t in context.tables)
    parts.append(f"### İZİNLİ VERİTABANI ŞEMASI\n{ddl_block}")

    if context.join_paths:
        joins = "\n".join(
            f"- {e.from_table}.{e.from_column} = {e.to_table}.{e.to_column}"
            for e in context.join_paths
        )
        parts.append(f"### FOREIGN KEY İLİŞKİLERİ\n{joins}")

    if context.metrics:
        metrics = "\n".join(
            f"- {m.name} (eşanlamlılar: {', '.join(m.aliases)}): {m.sql_expression}"
            + (f" | Varsayılan filtre: {' AND '.join(m.default_filters)}" if m.default_filters else "")
            for m in context.metrics
        )
        parts.append(f"### ONAYLI ŞİRKET METRİKLERİ\n{metrics}")

    if context.examples:
        ex_lines = "\n".join(
            f"Soru: {ex.question}\nSQL: {ex.sql}" for ex in context.examples[:4]
        )
        parts.append(f"### DOĞRULANMIŞ ÖRNEK SORGULAR\n{ex_lines}")

    if history:
        hist_lines = []
        for turn in history[-4:]:
            line = f"{turn.role.upper()}: {turn.content}"
            if turn.sql:
                line += f"\n  [Önceki SQL]: {turn.sql}"
            hist_lines.append(line)
        parts.append("### SOHBET GEÇMİŞİ\n" + "\n".join(hist_lines))

    q_block = f"### KULLANICI SORUSU\n{question}"
    if clarification_choice:
        q_block += f"\nKullanıcının netleştirme seçimi: {clarification_choice}"
    parts.append(q_block)

    return "\n\n".join(parts)


def build_repair_prompt(
    original_user_prompt: str,
    failed_sql: str,
    error_messages: list[str],
) -> str:
    errors = "\n".join(f"- {msg}" for msg in error_messages)
    return (
        f"{original_user_prompt}\n\n"
        f"### ÖNCEKİ HATALI SQL (DÜZELTİLMELİ)\n{failed_sql}\n\n"
        f"### DOĞRULAMA / POSTGRESQL HATALARI\n{errors}\n\n"
        "Yukarıdaki hataları gidererek geçerli ve salt-okunur PostgreSQL SELECT sorgusunu "
        "aynı JSON formatında yeniden üret."
    )
