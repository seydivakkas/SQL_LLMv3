import { useState } from "react";
import { RefreshCw } from "lucide-react";
import { fetchSchema } from "../api/client";
import type { SchemaSnapshot } from "../api/contracts";

const DEMO_CONNECTION_ID = "00000000-0000-0000-0000-000000000001";

export function SourcesPage() {
  const [schema, setSchema] = useState<SchemaSnapshot | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadSchema = async (refresh = false) => {
    setLoading(true);
    setError(null);
    try {
      setSchema(await fetchSchema(DEMO_CONNECTION_ID, refresh));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Şema yüklenemedi.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      <h1 className="page-title">Veri Kaynakları</h1>
      <p className="page-subtitle">
        Salt-okunur PostgreSQL bağlantılarınız, izinli tablolar ve PK/FK ilişkileri.
      </p>

      <div className="card">
        <div className="meta-bar">
          <div>
            <strong style={{ color: "#0f172a" }}>Varsayılan PostgreSQL Bağlantısı</strong>
            <div style={{ fontSize: 13 }}>Salt-okunur + RLS korumalı şema keşfi</div>
          </div>
          <button type="button" className="btn btn-primary" onClick={() => void loadSchema(true)} disabled={loading}>
            <RefreshCw size={14} /> {loading ? "Taranıyor..." : "Şemayı Tara"}
          </button>
        </div>
      </div>

      {error && (
        <div className="card">
          <div className="alert-error">{error}</div>
        </div>
      )}

      {schema && (
        <div className="dashboard-grid">
          {schema.tables.map((t) => (
            <div key={`${t.schema_name}.${t.name}`} className="card">
              <strong style={{ fontSize: 15 }}>
                {t.schema_name}.{t.name}
              </strong>
              <ul style={{ paddingLeft: 18, margin: "10px 0 0", fontSize: 13 }}>
                {t.columns.map((c) => (
                  <li key={c.name}>
                    <code>{c.name}</code> — {c.data_type} {c.is_pk ? "🔑 PK" : ""}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
