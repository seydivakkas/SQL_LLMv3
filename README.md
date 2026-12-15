# SQL_LLMv3 — TRSQL Clean Core

Kurumsal PostgreSQL veritabanları için güvenli, açıklanabilir ve ticarileştirilebilir **Türkçe Text-to-SQL & Analitik Platformu** çekirdeği.

## Mimari (6 Çekirdek Modül)

- `backend/core/` — Pydantic v2 veri sözleşmeleri (`contracts.py`) ve ayarlar (`config.py`)
- `backend/connections/` — Salt-okunur + RLS korumalı PostgreSQL bağlantı havuzu (`pg_pool.py`) ve şema keşfi (`introspector.py`)
- `backend/semantic/` — PK/FK JOIN grafı (`join_graph.py`) ve yetki-öncelikli Türkçe Schema Linking (`linker.py`)
- `backend/sql_agent/` — Hibrit Cloud/Local `LLMProvider`, `prompt_builder.py`, fail-closed `SQLGlot` + `EXPLAIN` doğrulayıcı (`validator.py`) ve self-heal `pipeline.py`
- `backend/analytics/` — Deterministik `ChartSpec` grafik önerici (`chart_recommender.py`)
- `backend/api/` — FastAPI router'ları (`routes/query.py`) ve uygulama girişi (`main.py`)

## Hızlı Başlangıç

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

### API Çalıştırma

```bash
cp .env.example .env
uvicorn backend.main:app --reload
```
