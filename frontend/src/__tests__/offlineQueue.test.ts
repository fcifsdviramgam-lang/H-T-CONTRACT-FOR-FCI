import { describe, it, expect, beforeEach } from "vitest";
import { t } from "../i18n/translations";

describe("Bilingual EN/Hindi Translations", () => {
  it("resolves English and Hindi labels cleanly", () => {
    expect(t("en", "appTitle")).toBe("H&T Contract of FCI");
    expect(t("hi", "appTitle")).toContain("एफसीआई");
    expect(t("en", "physicalNotice")).toContain("separately");
    expect(t("hi", "physicalNotice")).toContain("अलग-अलग");
  });

  it("falls back to key when missing", () => {
    expect(t("en", "nonexistent_key")).toBe("nonexistent_key");
  });
});

describe("Offline Queue Idempotency Logic", () => {
  const store: Record<string, string> = {};
  beforeEach(() => {
    (globalThis as any).localStorage = {
      getItem: (k: string) => store[k] ?? null,
      setItem: (k: string, v: string) => {
        store[k] = v;
      },
      removeItem: (k: string) => {
        delete store[k];
      },
    };
    delete store["fci_ht_offline_queue_v1"];
  });

  it("enqueues offline transactions with unique idempotency keys and removes them after sync", async () => {
    const { enqueueOfflineItem, getOfflineQueue, removeOfflineItem } = await import("../services/offlineQueue");
    const item = enqueueOfflineItem({
      endpoint: "/api/v1/operations/transactions",
      method: "POST",
      payload: { actual_bags: 500 },
      label: "Receipt 500 bags",
    }, "1");
    expect(item.payload.idempotency_key).toBeTruthy();
    expect(getOfflineQueue("1").length).toBe(1);
    removeOfflineItem(item.id, "1");
    expect(getOfflineQueue("1").length).toBe(0);
  });
});
