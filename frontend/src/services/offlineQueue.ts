import { OfflineDraftItem } from "../types";

const QUEUE_KEY = "fci_ht_offline_queue_v1";
const LAST_SEL_KEY = "fci_ht_last_quick_selection_v1";

export function getOfflineQueue(): OfflineDraftItem[] {
  try {
    const raw = localStorage.getItem(QUEUE_KEY);
    return raw ? JSON.parse(raw) : [];
  } catch {
    return [];
  }
}

export function enqueueOfflineItem(item: Omit<OfflineDraftItem, "id" | "createdAt">): OfflineDraftItem {
  const id = `idem-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
  const entry: OfflineDraftItem = {
    ...item,
    id,
    payload: { ...item.payload, idempotency_key: id },
    createdAt: new Date().toISOString(),
  };
  const q = getOfflineQueue();
  q.push(entry);
  localStorage.setItem(QUEUE_KEY, JSON.stringify(q));
  return entry;
}

export function removeOfflineItem(id: string): void {
  const q = getOfflineQueue().filter((x) => x.id !== id);
  localStorage.setItem(QUEUE_KEY, JSON.stringify(q));
}

export function saveLastQuickSelection(sel: Record<string, unknown>): void {
  try {
    localStorage.setItem(LAST_SEL_KEY, JSON.stringify(sel));
  } catch {
    // Ignore storage quota errors
  }
}

export function getLastQuickSelection(): Record<string, unknown> | null {
  try {
    const raw = localStorage.getItem(LAST_SEL_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}
