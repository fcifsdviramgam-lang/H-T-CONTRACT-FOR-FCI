import { OfflineDraftItem } from "../types";

const QUEUE_KEY = "fci_ht_offline_queue_v1";
const LAST_SEL_KEY = "fci_ht_last_quick_selection_v1";

function readQueue(): OfflineDraftItem[] {
  try {
    const raw = localStorage.getItem(QUEUE_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export function getOfflineQueue(ownerId?: string | null): OfflineDraftItem[] {
  return ownerId ? readQueue().filter((item) => item.ownerId === ownerId) : [];
}

export function getLegacyOfflineQueue(): OfflineDraftItem[] {
  return readQueue().filter((item) => !item.ownerId);
}

function stable(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(stable).join(",")}]`;
  if (value && typeof value === "object") return `{${Object.keys(value).sort().map((key) => `${JSON.stringify(key)}:${stable((value as Record<string, unknown>)[key])}`).join(",")}}`;
  return JSON.stringify(value) ?? "null";
}

export function enqueueOfflineItem(item: Omit<OfflineDraftItem, "id" | "createdAt" | "ownerId">, ownerId: string): OfflineDraftItem {
  if (!ownerId) throw new Error("Sign in before saving an offline draft.");
  const id = typeof item.payload.idempotency_key === "string" && item.payload.idempotency_key
    ? item.payload.idempotency_key : `idem-${crypto.randomUUID()}`;
  const entry: OfflineDraftItem = {
    ...item,
    id,
    ownerId,
    payload: { ...item.payload, idempotency_key: id },
    createdAt: new Date().toISOString(),
  };
  const q = readQueue();
  const existing = q.find((draft) => draft.id === id);
  if (existing) {
    if (existing.ownerId !== ownerId || existing.endpoint !== entry.endpoint || existing.method !== entry.method || stable(existing.payload) !== stable(entry.payload)) {
      throw new Error("An offline draft already uses this request key with different details. Review the saved draft before retrying.");
    }
    return existing;
  }
  q.push(entry);
  localStorage.setItem(QUEUE_KEY, JSON.stringify(q));
  return entry;
}

export function removeOfflineItem(id: string, ownerId: string): void {
  const q = readQueue().filter((item) => !(item.id === id && item.ownerId === ownerId));
  localStorage.setItem(QUEUE_KEY, JSON.stringify(q));
}

export function assignLegacyOfflineItem(id: string, ownerId: string): void {
  if (!ownerId) throw new Error("Choose the original account for this draft.");
  const q = readQueue();
  const item = q.find((draft) => draft.id === id && !draft.ownerId);
  if (!item) throw new Error("This draft has already been reviewed. Refresh the list.");
  if (!item.payload.idempotency_key) item.payload = { ...item.payload, idempotency_key: item.id };
  item.ownerId = ownerId;
  localStorage.setItem(QUEUE_KEY, JSON.stringify(q));
}

export function saveLastQuickSelection(sel: Record<string, unknown>, ownerId: string): void {
  try {
    localStorage.setItem(`${LAST_SEL_KEY}:${ownerId}`, JSON.stringify(sel));
  } catch {
    // Ignore storage quota errors
  }
}

export function getLastQuickSelection(ownerId: string): Record<string, unknown> | null {
  try {
    const raw = localStorage.getItem(`${LAST_SEL_KEY}:${ownerId}`);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}
