import { Trash2 } from "lucide-react";
import type { PinnedCard } from "../api/contracts";
import { ChartRenderer } from "../components/ChartRenderer";

interface Props {
  cards: PinnedCard[];
  onRemoveCard: (id: string) => void;
}

export function DashboardsPage({ cards, onRemoveCard }: Props) {
  return (
    <div>
      <h1 className="page-title">Panolar (Dashboards)</h1>
      <p className="page-subtitle">
        Sohbet ekranında &ldquo;Panoya Pinle&rdquo; ile kaydettiğiniz canlı şirket grafikleri burada toplanır.
      </p>

      {cards.length === 0 ? (
        <div className="card" style={{ color: "#64748b", textAlign: "center", padding: 40 }}>
          Henüz pinlenmiş bir grafik yok. Sohbet &amp; Analiz ekranından bir soru sorup panoya ekleyin.
        </div>
      ) : (
        <div className="dashboard-grid">
          {cards.map((c) => (
            <div key={c.id} className="card">
              <div className="meta-bar" style={{ marginBottom: 12 }}>
                <strong style={{ color: "#0f172a", fontSize: 15 }}>{c.title}</strong>
                <button type="button" className="btn" onClick={() => onRemoveCard(c.id)}>
                  <Trash2 size={14} />
                </button>
              </div>
              <ChartRenderer spec={c.chart} data={c.data} />
              <div className="meta-bar" style={{ marginTop: 8 }}>
                <span>Pinlendi: {c.pinnedAt}</span>
                <span>{c.data.row_count} satır</span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
