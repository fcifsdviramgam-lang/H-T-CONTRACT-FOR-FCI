import { enqueueOfflineItem, getOfflineQueue, removeOfflineItem } from "./offlineQueue";
import { getToken, setToken, getSessionOwner } from "./session";
export { getToken, setToken } from "./session";

type ApiOptions = RequestInit & { queueOfflineOnFail?: boolean; offlineLabel?: string };
const pendingWrites = new Map<string, Promise<any>>();
const idempotentCreatePaths = new Set(["/api/v1/operations", "/api/v1/operations/transactions", "/api/v1/trucks/trips", "/api/v1/workslips/generate", "/api/v1/bills/generate"]);

export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); this.name = "ApiError"; }
}

function errorMessage(detail: unknown, status: number): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((item) => `${item.loc?.slice(1).join(".") || "Input"}: ${item.msg || "Invalid value"}`).join("; ");
  return `Request failed (HTTP ${status}). Please retry.`;
}

async function perform<T>(path: string, options: ApiOptions): Promise<T> {
  if (!path.startsWith("/api/") && path !== "/health") throw new Error("Only application API URLs are allowed.");
  const { queueOfflineOnFail, offlineLabel, ...request } = options;
  const token = getToken();
  const owner = getSessionOwner();
  const headers = new Headers(request.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const method = (request.method || "GET").toUpperCase();
  if (typeof request.body === "string") {
    headers.set("Content-Type", "application/json");
    if (method === "POST" && idempotentCreatePaths.has(path)) {
      const payload = JSON.parse(request.body);
      payload.idempotency_key ||= crypto.randomUUID();
      request.body = JSON.stringify(payload);
    }
  }
  const controller = new AbortController();
  const abort = () => controller.abort();
  if (request.signal?.aborted) abort();
  request.signal?.addEventListener("abort", abort, { once: true });
  const timer = setTimeout(abort, 45000);
  let response: Response;
  try {
    response = await fetch(path, { ...request, method, headers, signal: controller.signal });
  } catch (error) {
    if (queueOfflineOnFail && owner && (method === "POST" || method === "PATCH") && typeof request.body === "string" && !request.signal?.aborted) {
      enqueueOfflineItem({ endpoint: path, method, payload: JSON.parse(request.body), label: offlineLabel || path }, owner);
      return { queuedOffline: true } as T;
    }
    if (controller.signal.aborted) throw new Error("Request timed out or was cancelled. Your entry has not been confirmed saved.");
    throw error;
  } finally {
    clearTimeout(timer);
    request.signal?.removeEventListener("abort", abort);
  }
  if (!response.ok) {
    let detail: unknown;
    try { detail = (await response.json()).detail; } catch { /* use status message */ }
    if (response.status === 401 && getToken() === token) {
      setToken(null);
      if (typeof window !== "undefined") window.dispatchEvent(new Event("fci:session-expired"));
    }
    throw new ApiError(errorMessage(detail, response.status), response.status);
  }
  if (response.status === 204) return null as T;
  return response.headers.get("content-type")?.includes("application/json") ? await response.json() as T : await response.blob() as T;
}

export async function apiFetch<T = any>(path: string, options: ApiOptions = {}): Promise<T> {
  const method = (options.method || "GET").toUpperCase();
  if (method === "GET" || !(typeof options.body === "string")) return perform<T>(path, options);
  const key = `${getSessionOwner()}:${method}:${path}:${options.body}`;
  if (pendingWrites.has(key)) return pendingWrites.get(key)!;
  const pending = perform<T>(path, options);
  pendingWrites.set(key, pending);
  try { return await pending; } finally { pendingWrites.delete(key); }
}

export async function syncOfflineQueue(): Promise<{ synced: number; conflicts: string[] }> {
  if (!getSessionOwner()) return { synced: 0, conflicts: ["Sign in before synchronizing your offline entries."] };
  const owner = getSessionOwner();
  let synced = 0;
  const conflicts: string[] = [];
  for (const item of getOfflineQueue()) {
    if (getSessionOwner() !== owner) break;
    try {
      await apiFetch(item.endpoint, { method: item.method, body: JSON.stringify(item.payload) });
      removeOfflineItem(item.id);
      synced += 1;
    } catch (error: any) { conflicts.push(`${item.label}: ${error?.message || "Sync failed"}`); }
  }
  return { synced, conflicts };
}

export async function downloadFile(path: string, filename: string): Promise<void> {
  const blob = await apiFetch<Blob>(path);
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
