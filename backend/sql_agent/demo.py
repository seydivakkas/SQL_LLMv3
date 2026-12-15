from backend.core.contracts import ClarificationPrompt
from backend.sql_agent.llm_provider import LLMDecision

SAMPLES = {
    'Son 6 ayın aylık toplam satış tutarı nedir?': """
        SELECT date_trunc('month', tarih)::date AS ay, SUM(tutar) AS ciro
        FROM satislar WHERE tarih >= date_trunc('month', CURRENT_DATE) - INTERVAL '5 months'
        GROUP BY 1 ORDER BY 1""",
    'En çok ciro yapan ilk 5 şehrimiz hangileri?': """
        SELECT m.sehir, SUM(s.tutar) AS ciro FROM satislar s
        JOIN musteriler m ON m.id = s.musteri_id
        GROUP BY m.sehir ORDER BY ciro DESC, m.sehir LIMIT 5""",
    'Kategori bazında satış dağılımı (oran olarak) nedir?': """
        SELECT kategori, ROUND(100.0 * SUM(tutar) / NULLIF(SUM(SUM(tutar)) OVER (), 0), 2) AS oran
        FROM satislar GROUP BY kategori ORDER BY oran DESC""",
}


class DemoProvider:
    async def generate_decision(self, system_prompt: str, user_prompt: str) -> LLMDecision:
        question = user_prompt.rsplit('### KULLANICI SORUSU\n', 1)[-1].strip()
        choice = question.splitlines()[-1].split(': ', 1)[-1]
        sql = SAMPLES.get(choice)
        if not sql:
            return LLMDecision(action='clarify', clarification=ClarificationPrompt(
                question='Anahtarsız demoda üç hazır sorgudan birini seçin:', options=list(SAMPLES)))
        return LLMDecision(action='sql', sql=sql, explanation='Demo: hazır SQL, canlı PostgreSQL sonucu')
