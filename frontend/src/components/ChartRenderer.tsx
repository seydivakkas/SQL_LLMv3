import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { ChartSpec, QueryExecutionResult, ValueFormat } from "../api/contracts";

const PALETTE = ["#2563eb", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6", "#06b6d4", "#ec4899"];

export function formatValue(val: unknown, fmt: ValueFormat): string {
  if (val === null || val === undefined) return "—";
  if (typeof val === "number") {
    if (fmt === "currency") {
      return new Intl.NumberFormat("tr-TR", {
        style: "currency",
        currency: "TRY",
        maximumFractionDigits: 2,
      }).format(val);
    }
    if (fmt === "percent") {
      return `%${new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 2 }).format(val)}`;
    }
    return new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 2 }).format(val);
  }
  return String(val);
}

interface Props {
  spec: ChartSpec;
  data: QueryExecutionResult;
}

export function ChartRenderer({ spec, data }: Props) {
  if (spec.chart_type === "table" || data.row_count === 0) {
    return null;
  }

  if (spec.chart_type === "kpi" && spec.y_fields[0]) {
    const field = spec.y_fields[0];
    const row = data.rows[0];
    const label = spec.x_field ? String(row[spec.x_field] ?? spec.title) : spec.title;
    return (
      <div className="kpi-box">
        <div className="kpi-label">{label}</div>
        <div className="kpi-value">{formatValue(row[field], spec.value_format)}</div>
      </div>
    );
  }

  const xKey = spec.x_field ?? data.columns[0];
  const yKeys = spec.y_fields.length > 0 ? spec.y_fields : [data.columns[1] ?? data.columns[0]];

  return (
    <div style={{ width: "100%", height: 320 }}>
      <ResponsiveContainer width="100%" height="100%">
        {spec.chart_type === "bar" ? (
          <BarChart data={data.rows} margin={{ top: 10, right: 20, left: 10, bottom: 20 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
            <XAxis dataKey={xKey} tick={{ fontSize: 12 }} />
            <YAxis tick={{ fontSize: 12 }} />
            <Tooltip formatter={(v) => formatValue(v, spec.value_format)} />
            <Legend />
            {yKeys.map((yk, idx) => (
              <Bar key={yk} dataKey={yk} fill={PALETTE[idx % PALETTE.length]} radius={[6, 6, 0, 0]} />
            ))}
          </BarChart>
        ) : spec.chart_type === "line" ? (
          <LineChart data={data.rows} margin={{ top: 10, right: 20, left: 10, bottom: 20 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
            <XAxis dataKey={xKey} tick={{ fontSize: 12 }} />
            <YAxis tick={{ fontSize: 12 }} />
            <Tooltip formatter={(v) => formatValue(v, spec.value_format)} />
            <Legend />
            {yKeys.map((yk, idx) => (
              <Line
                key={yk}
                type="monotone"
                dataKey={yk}
                stroke={PALETTE[idx % PALETTE.length]}
                strokeWidth={2.5}
                dot={{ r: 3.5 }}
              />
            ))}
          </LineChart>
        ) : spec.chart_type === "pie" ? (
          <PieChart>
            <Pie
              data={data.rows}
              dataKey={yKeys[0]}
              nameKey={xKey}
              cx="50%"
              cy="50%"
              outerRadius={110}
              label
            >
              {data.rows.map((_, idx) => (
                <Cell key={idx} fill={PALETTE[idx % PALETTE.length]} />
              ))}
            </Pie>
            <Tooltip formatter={(v) => formatValue(v, spec.value_format)} />
            <Legend />
          </PieChart>
        ) : (
          <ScatterChart margin={{ top: 10, right: 20, left: 10, bottom: 20 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
            <XAxis type="number" dataKey={xKey} name={xKey} tick={{ fontSize: 12 }} />
            <YAxis type="number" dataKey={yKeys[0]} name={yKeys[0]} tick={{ fontSize: 12 }} />
            <Tooltip cursor={{ strokeDasharray: "3 3" }} />
            <Scatter name={spec.title} data={data.rows} fill={PALETTE[0]} />
          </ScatterChart>
        )}
      </ResponsiveContainer>
    </div>
  );
}
