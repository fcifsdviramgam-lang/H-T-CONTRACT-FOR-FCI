import { OfflineDraftItem } from "../types";
import { getSessionOwner } from "./session";

const QUEUE_KEY = "fci_ht_offline_queue_v1";
const LAST_SEL_KEY = "fci_ht_last_quick_selection_v1";

function readAllDrafts(): OfflineDraftItem[] {
  try {
    const raw = localStorage.getItem(QUEUE_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export function getOfflineQueue(): OfflineDraftItem[] {
  const owner = getSessionOwner() || "anonymous";
  return readAllDrafts().filter((item) => (item.ownerId || "anonymous") === owner);
}

export function enqueueOfflineItem(item: Omit<OfflineDraftItem, "id" | "createdAt">, originalOwner?: string): OfflineDraftItem {
  const id = String(item.payload.idempotency_key || crypto.randomUUID());
  const ownerId = originalOwner || getSessionOwner() || "anonymous";
  const entry: OfflineDraftItem = {
    ...item,
    id,
    ownerId,
    payload: { ...item.payload, idempotency_key: id },
    createdAt: new Date().toISOString(),
  };
  const q = readAllDrafts();
  const duplicate = q.find((queued) => queued.id === id && queued.ownerId === ownerId);
  if (duplicate) return duplicate;
  q.push(entry);
  localStorage.setItem(QUEUE_KEY, JSON.stringify(q));
  return entry;
}

export function removeOfflineItem(id: string): void {
  const ownerId = getSessionOwner() || "anonymous";
  const q = readAllDrafts().filter((x) => x.id !== id || (x.ownerId || "anonymous") !== ownerId);
  localStorage.setItem(QUEUE_KEY, JSON.stringify(q));
}

export function saveLastQuickSelection(sel: Record<string, unknown>): void {
  try {
    localStorage.setItem(`${LAST_SEL_KEY}:${getSessionOwner() || "anonymous"}`, JSON.stringify(sel));
  } catch {
    // Ignore storage quota errors
  }
}

export function getLastQuickSelection(): Record<string, unknown> | null {
  try {
    const raw = localStorage.getItem(`${LAST_SEL_KEY}:${getSessionOwner() || "anonymous"}`);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}
