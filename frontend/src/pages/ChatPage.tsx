import { useState } from "react";
import { Pin, Send, Sparkles } from "lucide-react";
import { runQuery } from "../api/client";
import type { ConversationTurn, PinnedCard, QueryResponse } from "../api/contracts";
import { ChartRenderer } from "../components/ChartRenderer";
import { DataTable } from "../components/DataTable";
import { SqlDrawer } from "../components/SqlDrawer";

const DEMO_CONNECTION_ID = "00000000-0000-0000-0000-000000000001";
const SAMPLE_QUESTIONS = [
  "Son 6 ayın aylık toplam satış tutarı nedir?",
  "En çok ciro yapan ilk 5 şehrimiz hangileri?",
  "Kategori bazında satış dağılımı (oran olarak) nedir?",
];

interface MessageItem {
  question: string;
  response: QueryResponse;
}

interface Props {
  onPinCard: (card: PinnedCard) => void;
}

export function ChatPage({ onPinCard }: Props) {
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [items, setItems] = useState<MessageItem[]>([]);

  const submitQuestion = async (q: string, clarificationChoice?: string) => {
    const trimmed = q.trim();
    if (!trimmed || loading) return;

    setLoading(true);
    setError(null);

    const history: ConversationTurn[] = items.slice(-3).flatMap((m) => [
      { role: "user", content: m.question },
      {
        role: "assistant",
        content: m.response.explanation ?? "",
        sql: m.response.sql ?? null,
      },
    ]);

    try {
      const response = await runQuery({
        connection_id: DEMO_CONNECTION_ID,
        question: trimmed,
        conversation_id: conversationId,
        history,
        clarification_choice: clarificationChoice ?? null,
      });
      setConversationId(response.conversation_id);
      setItems((prev) => [{ question: trimmed, response }, ...prev]);
      setQuestion("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Bilinmeyen bir hata oluştu.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      <h1 className="page-title">Sohbet &amp; Analiz</h1>
      <p className="page-subtitle">
        Şirket veritabanınıza Türkçe sorun; güvenli SQL, otomatik grafik ve tablolar anında oluşsun.
      </p>

      <div className="card">
        <form
          className="prompt-form"
          onSubmit={(e) => {
            e.preventDefault();
            void submitQuestion(question);
          }}
        >
          <input
            className="prompt-input"
            placeholder="Örn: Geçen ay Trabzon'daki en çok satış yapan 5 bayimiz hangileri?"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            disabled={loading}
          />
          <button type="submit" className="btn btn-primary" disabled={loading || !question.trim()}>
            <Send size={15} />
            {loading ? "Analiz ediliyor..." : "Sor"}
          </button>
        </form>

        <div className="chips">
          {SAMPLE_QUESTIONS.map((sq) => (
            <button
              key={sq}
              type="button"
              className="chip"
              onClick={() => void submitQuestion(sq)}
            >
              <Sparkles size={12} style={{ marginRight: 4, verticalAlign: -1 }} />
              {sq}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="card">
          <div className="alert-error">{error}</div>
        </div>
      )}

      {items.map(({ question: q, response }) => (
        <div key={response.query_id} className="card">
          <div className="meta-bar" style={{ marginBottom: 10 }}>
            <strong style={{ fontSize: 16, color: "#0f172a" }}>{q}</strong>
            {response.status === "completed" && response.chart && response.data && response.sql && (
              <button
                type="button"
                className="btn"
                onClick={() =>
                  onPinCard({
                    id: response.query_id,
                    title: response.chart!.title,
                    question: q,
                    sql: response.sql!,
                    chart: response.chart!,
                    data: response.data!,
                    pinnedAt: new Date().toLocaleTimeString("tr-TR"),
                  })
                }
              >
                <Pin size={14} /> Panoya Pinle
              </button>
            )}
          </div>

          {response.warnings.map((w, i) => (
            <div key={i} className="alert-warning">
              {w}
            </div>
          ))}

          {response.status === "needs_clarification" && response.clarification && (
            <div>
              <p style={{ marginTop: 0, fontWeight: 500 }}>{response.clarification.question}</p>
              <div className="chips">
                {response.clarification.options.map((opt) => (
                  <button
                    key={opt}
                    type="button"
                    className="btn btn-primary"
                    onClick={() => void submitQuestion(q, opt)}
                  >
                    {opt}
                  </button>
                ))}
              </div>
            </div>
          )}

          {(response.status === "rejected" || response.status === "error") && (
            <div className="alert-error">
              {response.error_message ?? "Sorgu işlenemedi."}
            </div>
          )}

          {response.status === "completed" && (
            <>
              {response.explanation && (
                <p style={{ marginTop: 0, color: "#334155", fontSize: 14.5 }}>
                  {response.explanation}
                </p>
              )}
              {response.chart && response.data && (
                <ChartRenderer spec={response.chart} data={response.data} />
              )}
              {response.data && <DataTable data={response.data} />}
            </>
          )}

          {response.sql && (
            <SqlDrawer
              sql={response.sql}
              retriesUsed={response.retries_used}
              totalMs={response.total_ms}
            />
          )}
        </div>
      ))}
    </div>
  );
}
