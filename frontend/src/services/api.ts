import { enqueueOfflineItem, getOfflineQueue, removeOfflineItem } from "./offlineQueue";

const TOKEN_KEY = "fci_ht_jwt_token";

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null): void {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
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
        msg = err.detail || JSON.stringify(err);
      } catch {
        // fallback
      }
      throw new Error(msg);
    }
    const ct = res.headers.get("content-type") || "";
    if (ct.includes("application/json")) return (await res.json()) as T;
    return (await res.blob()) as unknown as T;
  } catch (err) {
    if (
      options.queueOfflineOnFail &&
      (options.method === "POST" || options.method === "PATCH") &&
      typeof options.body === "string" &&
      !navigator.onLine
    ) {
      enqueueOfflineItem({
        endpoint: path,
        method: options.method,
        payload: JSON.parse(options.body),
        label: options.offlineLabel || path,
      });
      return { queuedOffline: true } as unknown as T;
    }
    throw err;
  }
}

export async function syncOfflineQueue(): Promise<{ synced: number; conflicts: string[] }> {
  const queue = getOfflineQueue();
  let synced = 0;
  const conflicts: string[] = [];
  for (const item of queue) {
    try {
      await apiFetch(item.endpoint, {
        method: item.method,
        body: JSON.stringify(item.payload),
      });
      removeOfflineItem(item.id);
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
