export type ApiEnvelope<T> = { dados: T; meta?: Record<string, unknown> };
export class AnoiApiError extends Error {
  constructor(message: string, public status?: number) { super(message); this.name = "AnoiApiError"; }
}
const base = (import.meta.env.VITE_ANOI_API_BASE || "/api/v1").replace(/\/$/, "");
export async function anoiGet<T>(path: string, signal?: AbortSignal): Promise<T> {
  return request<T>(path, { method: "GET", signal });
}
export async function anoiGetWithMeta<T>(path: string, signal?: AbortSignal): Promise<{ data: T; meta: Record<string, any> }> {
  const result = await requestEnvelope<T>(path, { method: "GET", signal });
  return { data: result.data, meta: result.meta };
}
export async function anoiPost<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  return request<T>(path, { method: "POST", signal, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
}
async function request<T>(path: string, init: RequestInit): Promise<T> {
  return (await requestEnvelope<T>(path, init)).data;
}
async function requestEnvelope<T>(path: string, init: RequestInit): Promise<{ data: T; meta: Record<string, any> }> {
  let response: Response;
  try { response = await fetch(`${base}${path}`, init); }
  catch (e) { if ((e as Error).name === "AbortError") throw e; throw new AnoiApiError("Não foi possível ligar ao backend ANOI. Confirme se a API está ativa."); }
  const type = response.headers.get("content-type") || "";
  const payload = type.includes("json") ? await response.json() : await response.text();
  if (!response.ok) throw new AnoiApiError(payload?.erro?.mensagem || `A API ANOI respondeu ${response.status}.`, response.status);
  if (payload && typeof payload === "object" && "dados" in payload) {
    return { data: payload.dados as T, meta: payload.meta || {} };
  }
  return { data: payload as T, meta: {} };
}
