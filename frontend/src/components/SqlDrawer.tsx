import { useState } from "react";
import { Check, ChevronDown, ChevronRight, Code2, Copy } from "lucide-react";

interface Props {
  sql: string;
  retriesUsed: number;
  totalMs: number;
}

export function SqlDrawer({ sql, retriesUsed, totalMs }: Props) {
  const [open, setOpen] = useState(false);
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    await navigator.clipboard.writeText(sql);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <div style={{ marginTop: 12 }}>
      <div className="meta-bar">
        <button type="button" className="btn" onClick={() => setOpen((v) => !v)}>
          <Code2 size={15} />
          Üretilen PostgreSQL Sorgusu
          {open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        </button>
        <span>
          Toplam: {totalMs} ms · Self-heal: {retriesUsed}
        </span>
      </div>
      {open && (
        <div style={{ position: "relative" }}>
          <button
            type="button"
            className="btn"
            onClick={handleCopy}
            style={{ position: "absolute", top: 18, right: 10, padding: "5px 10px", fontSize: 12 }}
          >
            {copied ? <Check size={13} /> : <Copy size={13} />}
            {copied ? "Kopyalandı" : "Kopyala"}
          </button>
          <pre className="sql-code">{sql}</pre>
        </div>
      )}
    </div>
  );
}
