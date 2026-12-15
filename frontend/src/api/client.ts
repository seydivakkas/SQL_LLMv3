import type { QueryRequest, QueryResponse, SchemaSnapshot } from "./contracts";

const API_BASE = "/api/v1";

export async function runQuery(payload: QueryRequest): Promise<QueryResponse> {
  const res = await fetch(`${API_BASE}/query`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`API Hatası (${res.status}): ${detail}`);
  }
  return (await res.json()) as QueryResponse;
}

export async function fetchSchema(
  connectionId: string,
  refresh = false
): Promise<SchemaSnapshot> {
  const qs = refresh ? "?refresh=true" : "";
  const res = await fetch(`${API_BASE}/connections/${connectionId}/schema${qs}`);
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`Şema alınamadı (${res.status}): ${detail}`);
  }
  return (await res.json()) as SchemaSnapshot;
}
