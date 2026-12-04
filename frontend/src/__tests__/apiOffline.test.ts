// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { apiFetch, setToken, syncOfflineQueue } from "../services/api";
import { assignLegacyOfflineItem, enqueueOfflineItem, getLegacyOfflineQueue, getOfflineQueue } from "../services/offlineQueue";

const fetchMock = vi.fn();
const token = (id: string) => `header.${btoa(JSON.stringify({ sub: id }))}.signature`;
const path = "/api/v1/operations/transactions";
const success = () => new Response(JSON.stringify({ id: 1 }), { headers: { "Content-Type": "application/json" } });
beforeEach(() => { localStorage.clear(); fetchMock.mockReset(); vi.stubGlobal("fetch", fetchMock); setToken(token("1")); });
afterEach(() => vi.unstubAllGlobals());

describe("offline request integrity", () => {
  it("preserves the first request key when a lost response is queued and retried", async () => {
    fetchMock.mockRejectedValue(new TypeError("Connection lost after sending request"));
    const body = JSON.stringify({ operation_id: 10, actual_bags: 100, idempotency_key: "handling-original-request" });
    for (let attempt = 0; attempt < 2; attempt++) {
      expect(await apiFetch(path, { method: "POST", body, queueOfflineOnFail: true })).toEqual({ queuedOffline: true });
    }
    const drafts = getOfflineQueue("1");
    expect(drafts).toHaveLength(1);
    expect(drafts[0].payload.idempotency_key).toBe("handling-original-request");
    expect(drafts[0].ownerId).toBe("1");
    expect(getOfflineQueue("2")).toHaveLength(0);
    fetchMock.mockReset().mockResolvedValue(success());
    expect(await syncOfflineQueue()).toEqual({ synced: 1, conflicts: [] });
    expect(JSON.parse(fetchMock.mock.calls[0][1].body).idempotency_key).toBe("handling-original-request");
    expect(getOfflineQueue("1")).toHaveLength(0);
  });

  it("does not queue server rejections or expose validation input values", async () => {
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ detail: "No permission" }), { status: 403 }));
    await expect(apiFetch(path, { method: "POST", body: "{}", queueOfflineOnFail: true })).rejects.toThrow("No permission");
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ detail: [{ msg: "Invalid quantity", input: "private-input-value" }] }), { status: 422 }));
    await expect(apiFetch(path, { method: "POST", body: "{}", queueOfflineOnFail: true })).rejects.toThrow(/^Invalid quantity$/);
    expect(getOfflineQueue("1")).toHaveLength(0);
  });

  it("never syncs another account's drafts or unassigned older drafts", async () => {
    localStorage.setItem("fci_ht_offline_queue_v1", JSON.stringify([{ id: "legacy-key", createdAt: "2026-12-04", endpoint: path,
      method: "POST", payload: { actual_bags: 20 }, label: "Older draft" }]));
    enqueueOfflineItem({ endpoint: path, method: "POST", payload: { actual_bags: 100 }, label: "Account one" }, "1");
    setToken(token("2"));
    expect(await syncOfflineQueue()).toEqual({ synced: 0, conflicts: [] });
    expect(fetchMock).not.toHaveBeenCalled();
    expect(getLegacyOfflineQueue()).toHaveLength(1);
    expect(getOfflineQueue("1")).toHaveLength(1);
    assignLegacyOfflineItem("legacy-key", "2");
    expect(getLegacyOfflineQueue()).toHaveLength(0);
    expect(getOfflineQueue("2")[0].payload).toEqual({ actual_bags: 20, idempotency_key: "legacy-key" });
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("stops syncing if the signed-in account changes during a request", async () => {
    for (const key of ["account-one-first", "account-one-second"]) {
      enqueueOfflineItem({ endpoint: path, method: "POST", payload: { actual_bags: 100, idempotency_key: key }, label: key }, "1");
    }
    fetchMock.mockImplementation(async () => { setToken(token("2")); return success(); });
    const result = await syncOfflineQueue();
    expect(result.synced).toBe(1);
    expect(result.conflicts[0]).toContain("account changed");
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0][1].headers.Authorization).toBe(`Bearer ${token("1")}`);
    expect(getOfflineQueue("1")).toHaveLength(1);
    expect(getOfflineQueue("2")).toHaveLength(0);
  });

  it("keeps the original draft if a key is reused with different details or owner", () => {
    const draft = { endpoint: path, method: "POST" as const, payload: { actual_bags: 100, idempotency_key: "stable-draft-key" }, label: "Original" };
    enqueueOfflineItem(draft, "1");
    expect(() => enqueueOfflineItem({ ...draft, payload: { ...draft.payload, actual_bags: 110 } }, "1")).toThrow(/different details/);
    expect(() => enqueueOfflineItem(draft, "2")).toThrow(/different details/);
    expect(getOfflineQueue("1")[0].payload.actual_bags).toBe(100);
    expect(getOfflineQueue("2")).toHaveLength(0);
  });
});
