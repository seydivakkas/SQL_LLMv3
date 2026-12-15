import { Download } from "lucide-react";
import type { QueryExecutionResult } from "../api/contracts";

interface Props {
  data: QueryExecutionResult;
}

function downloadCsv(data: QueryExecutionResult) {
  const escapeCell = (v: unknown) => {
    const s = v === null || v === undefined ? "" : String(v);
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const header = data.columns.map(escapeCell).join(",");
  const body = data.rows
    .map((r) => data.columns.map((c) => escapeCell(r[c])).join(","))
    .join("\n");
  const blob = new Blob(["\uFEFF" + header + "\n" + body], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "trsql-sonuc.csv";
  a.click();
  URL.revokeObjectURL(url);
}

export function DataTable({ data }: Props) {
  if (data.columns.length === 0) return null;

  return (
    <div style={{ marginTop: 14 }}>
      <div className="meta-bar" style={{ marginBottom: 8 }}>
        <span>
          {data.row_count} satır · {data.columns.length} sütun · {data.execution_ms} ms
        </span>
        <button type="button" className="btn" onClick={() => downloadCsv(data)}>
          <Download size={14} /> CSV İndir
        </button>
      </div>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              {data.columns.map((col) => (
                <th key={col}>{col}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.rows.map((row, idx) => (
              <tr key={idx}>
                {data.columns.map((col) => {
                  const val = row[col];
                  const formatted =
                    typeof val === "number"
                      ? new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 2 }).format(val)
                      : val === null || val === undefined
                        ? "—"
                        : String(val);
                  return <td key={col}>{formatted}</td>;
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
