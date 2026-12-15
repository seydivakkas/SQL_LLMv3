import { useState } from "react";
import { BookOpen, Database, LayoutDashboard, MessageSquare } from "lucide-react";
import type { PinnedCard } from "./api/contracts";
import { ChatPage } from "./pages/ChatPage";
import { DashboardsPage } from "./pages/DashboardsPage";
import { SemanticPage } from "./pages/SemanticPage";
import { SourcesPage } from "./pages/SourcesPage";

type Tab = "chat" | "dashboards" | "sources" | "semantic";

export function App() {
  const [tab, setTab] = useState<Tab>("chat");
  const [pinnedCards, setPinnedCards] = useState<PinnedCard[]>([]);

  const handlePin = (card: PinnedCard) => {
    setPinnedCards((prev) =>
      prev.some((c) => c.id === card.id) ? prev : [card, ...prev]
    );
  };

  const handleRemove = (id: string) => {
    setPinnedCards((prev) => prev.filter((c) => c.id !== id));
  };

  return (
    <div className="layout">
      <aside className="sidebar">
        <div className="brand">
          TRSQL <span>v3</span>
        </div>
        <button
          type="button"
          className={`nav-btn ${tab === "chat" ? "active" : ""}`}
          onClick={() => setTab("chat")}
        >
          <MessageSquare size={17} /> Sohbet &amp; Analiz
        </button>
        <button
          type="button"
          className={`nav-btn ${tab === "dashboards" ? "active" : ""}`}
          onClick={() => setTab("dashboards")}
        >
          <LayoutDashboard size={17} /> Panolar ({pinnedCards.length})
        </button>
        <button
          type="button"
          className={`nav-btn ${tab === "sources" ? "active" : ""}`}
          onClick={() => setTab("sources")}
        >
          <Database size={17} /> Veri Kaynakları
        </button>
        <button
          type="button"
          className={`nav-btn ${tab === "semantic" ? "active" : ""}`}
          onClick={() => setTab("semantic")}
        >
          <BookOpen size={17} /> Semantik &amp; Yetki
        </button>
      </aside>

      <main className="main">
        {tab === "chat" && <ChatPage onPinCard={handlePin} />}
        {tab === "dashboards" && (
          <DashboardsPage cards={pinnedCards} onRemoveCard={handleRemove} />
        )}
        {tab === "sources" && <SourcesPage />}
        {tab === "semantic" && <SemanticPage />}
      </main>
    </div>
  );
}
