import { enqueueOfflineItem, getOfflineQueue, removeOfflineItem } from "./offlineQueue";

const TOKEN_KEY = "fci_ht_jwt_token";

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null): void {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); }
}

function tokenOwner(token: string | null): string | null {
  try {
    const payload = JSON.parse(atob((token || "").split(".")[1].replace(/-/g, "+").replace(/_/g, "/")));
    return /^\d+$/.test(String(payload.sub)) ? String(payload.sub) : null;
  } catch { return null; }
}

export async function apiFetch<T = any>(
  path: string,
  options: RequestInit & { queueOfflineOnFail?: boolean; offlineLabel?: string } = {}
): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string>),
  };
  if (token) headers["Authorization"] = `Bearer ${token}`;
  if (!(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }

  try {
    const res = await fetch(path, { ...options, headers });
    if (!res.ok) {
      let msg = `HTTP ${res.status}`;
      try {
        const err = await res.json();
        msg = typeof err.detail === "string" ? err.detail : Array.isArray(err.detail)
          ? err.detail.map((entry: { msg?: string }) => entry.msg || "Invalid input").join("; ") : `Request failed (${res.status})`;
      } catch {
        // fallback
      }
      throw new ApiError(msg, res.status);
    }
    const ct = res.headers.get("content-type") || "";
    if (ct.includes("application/json")) return (await res.json()) as T;
    return (await res.blob()) as unknown as T;
  } catch (err) {
    if (
      options.queueOfflineOnFail &&
      (options.method === "POST" || options.method === "PATCH") &&
      typeof options.body === "string" &&
      !(err instanceof ApiError) && !(err instanceof DOMException && err.name === "AbortError")
    ) {
      const ownerId = tokenOwner(token);
      if (!ownerId) throw new Error("Sign in before saving an offline draft.");
      enqueueOfflineItem({
        endpoint: path,
        method: options.method,
        payload: JSON.parse(options.body),
        label: options.offlineLabel || path,
      }, ownerId);
      return { queuedOffline: true } as unknown as T;
    }
    throw err;
  }
}

export async function syncOfflineQueue(): Promise<{ synced: number; conflicts: string[] }> {
  const sessionToken = getToken();
  const ownerId = tokenOwner(sessionToken);
  if (!ownerId) return { synced: 0, conflicts: ["Sign in to sync your own offline drafts."] };
  const queue = getOfflineQueue(ownerId);
  let synced = 0;
  const conflicts: string[] = [];
  for (const item of queue) {
    if (getToken() !== sessionToken) { conflicts.push("The signed-in account changed. Remaining drafts were kept."); break; }
    if (!item.endpoint.startsWith("/api/v1/") || !["POST", "PATCH"].includes(item.method)) {
      conflicts.push(`${item.label}: This draft needs administrator review.`); continue;
    }
    try {
      await apiFetch(item.endpoint, {
        method: item.method,
        body: JSON.stringify(item.payload),
      });
      removeOfflineItem(item.id, ownerId);
      synced += 1;
    } catch (e: any) {
      conflicts.push(`${item.label}: ${e?.message || "Sync failed"}`);
    }
  }
  return { synced, conflicts };
}

export async function downloadFile(path: string, filename: string): Promise<void> {
  const blob = await apiFetch<Blob>(path);
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
