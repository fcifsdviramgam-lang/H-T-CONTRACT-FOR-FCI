import { OfflineDraftItem } from "../types";

const QUEUE_KEY = "fci_ht_offline_queue_v1";
const LAST_SEL_KEY = "fci_ht_last_quick_selection_v1";
const OWNER_KEY = 'fci_ht_offline_owner_v1';

export function setOfflineOwner(id: number | null): void {
  if (id === null) localStorage.removeItem(OWNER_KEY);
  else localStorage.setItem(OWNER_KEY, String(id));
}

function allOfflineItems(): OfflineDraftItem[] {
  try {
    const parsed = JSON.parse(localStorage.getItem(QUEUE_KEY) || '[]');
    return Array.isArray(parsed) ? parsed : [];
  } catch { return []; }
}

export function getOfflineQueue(): OfflineDraftItem[] {
  try {
    const owner = localStorage.getItem(OWNER_KEY);
    return owner ? allOfflineItems().filter((item) => item.ownerId === owner) : [];
  } catch {
    return [];
  }
}

export function enqueueOfflineItem(item: Omit<OfflineDraftItem, "id" | "createdAt">): OfflineDraftItem {
  const ownerId = localStorage.getItem(OWNER_KEY);
  if (!ownerId) throw new Error('Sign in before saving an offline draft.');
  const id = typeof item.payload.idempotency_key === 'string' ? item.payload.idempotency_key : crypto.randomUUID();
  const entry: OfflineDraftItem = {
    ...item,
    ownerId,
    id,
    payload: { ...item.payload, idempotency_key: id },
    createdAt: new Date().toISOString(),
  };
  const q = allOfflineItems();
  const existing = q.find((x) => x.id === id && x.ownerId === ownerId);
  if (existing) return existing;
  q.push(entry);
  localStorage.setItem(QUEUE_KEY, JSON.stringify(q));
  return entry;
}

export function removeOfflineItem(id: string): void {
  const ownerId = localStorage.getItem(OWNER_KEY);
  const q = allOfflineItems().filter((x) => x.id !== id || x.ownerId !== ownerId);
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
