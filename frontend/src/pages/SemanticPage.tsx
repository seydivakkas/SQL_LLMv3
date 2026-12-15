export function SemanticPage() {
  return (
    <div>
      <h1 className="page-title">Semantik Sözlük &amp; Yetkiler</h1>
      <p className="page-subtitle">
        Onaylı şirket KPI tanımları (örn. Net Ciro), Türkçe eşanlamlılar ve rol bazlı tablo/sütun izinleri.
      </p>

      <div className="card">
        <h3 style={{ marginTop: 0 }}>Örnek Onaylı KPI Sözleşmesi</h3>
        <pre className="sql-code">
{`Ad: Net Ciro
Eşanlamlılar: ciro, net satış, toplam satış
SQL İfadesi: SUM(fatura_tutar - iade_tutar)
Varsayılan Filtre: durum = 'ONAYLI'`}
        </pre>
        <p style={{ color: "#64748b", fontSize: 13.5, marginBottom: 0 }}>
          Backend <code>workspace/</code> kalıcı depo katmanı eklendiğinde bu ekrandan KPI, eşanlamlı ve
          onaylı few-shot örnekleri canlı olarak yönetilecektir.
        </p>
      </div>
    </div>
  );
}
