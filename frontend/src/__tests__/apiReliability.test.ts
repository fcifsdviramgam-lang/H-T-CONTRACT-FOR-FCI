import { beforeEach, afterEach, describe, it, expect, vi } from "vitest";
import { apiFetch, setToken } from "../services/api";
import { enqueueOfflineItem, getOfflineQueue } from "../services/offlineQueue";

const token = (id: string) => `test.${btoa(JSON.stringify({ sub: id }))}.test`;
beforeEach(() => {
  const data: Record<string, string> = {};
  vi.stubGlobal("localStorage", { getItem: (k: string) => data[k] ?? null, setItem: (k: string, v: string) => { data[k] = v; }, removeItem: (k: string) => { delete data[k]; } });
  vi.stubGlobal("navigator", { onLine: true });
  setToken(token("test-user-A"));
});
afterEach(() => vi.unstubAllGlobals());

describe("Reliable operational save and retry", () => {
  it("keeps an interrupted save with its original owner if login changes in flight", async () => {
    let fail!: (error: Error) => void;
    vi.stubGlobal("fetch", vi.fn(() => new Promise<Response>((_resolve, reject) => { fail = reject; })));
    const pending = apiFetch("/api/v1/operations/transactions", { method: "POST", body: JSON.stringify({ actual_bags: 100 }), queueOfflineOnFail: true });
    setToken(token("test-user-B"));
    fail(new TypeError("Connection interrupted"));
    await pending;
    expect(getOfflineQueue()).toHaveLength(0);
    setToken(token("test-user-A"));
    expect(getOfflineQueue()).toHaveLength(1);
  });

  it("does not expire a new session when an older request receives 401", async () => {
    let finish!: (response: Response) => void;
    vi.stubGlobal("fetch", vi.fn(() => new Promise<Response>((resolve) => { finish = resolve; })));
    const pending = apiFetch("/api/v1/auth/me");
    setToken(token("test-user-B"));
    finish(new Response(JSON.stringify({ detail: "Old session expired" }), { status: 401 }));
    await expect(pending).rejects.toThrow("Old session expired");
    expect(localStorage.getItem("fci_ht_jwt_token")).toBe(token("test-user-B"));
  });

  it("preserves the original request key in the offline queue", () => {
    const item = enqueueOfflineItem({ endpoint: "/api/v1/operations/transactions", method: "POST", payload: { idempotency_key: "original-request-key", actual_bags: 100 }, label: "Test" });
    expect(item.payload.idempotency_key).toBe("original-request-key");
  });

  it("does not synchronize another user's offline drafts", () => {
    enqueueOfflineItem({ endpoint: "/api/v1/operations/transactions", method: "POST", payload: { actual_bags: 100 }, label: "User A draft" });
    setToken(token("test-user-B"));
    expect(getOfflineQueue()).toHaveLength(0);
    setToken(token("test-user-A"));
    expect(getOfflineQueue()).toHaveLength(1);
  });

  it("does not report rejected server validation as queued success", async () => {
    vi.stubGlobal("navigator", { onLine: false });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: "Invalid bags" }), { status: 422, headers: { "content-type": "application/json" } })));
    await expect(apiFetch("/api/v1/operations/transactions", { method: "POST", body: JSON.stringify({ actual_bags: -1 }), queueOfflineOnFail: true })).rejects.toThrow("Invalid bags");
    expect(getOfflineQueue()).toHaveLength(0);
  });

  it("queues an uncertain network save with the same original request key", async () => {
    const fetcher = vi.fn().mockRejectedValue(new TypeError("Failed to fetch"));
    vi.stubGlobal("fetch", fetcher);
    const result = await apiFetch("/api/v1/operations/transactions", { method: "POST", body: JSON.stringify({ actual_bags: 100 }), queueOfflineOnFail: true });
    expect(result.queuedOffline).toBe(true);
    const sent = JSON.parse(fetcher.mock.calls[0][1].body);
    expect(sent.idempotency_key).toBeTruthy();
    expect(getOfflineQueue()[0].payload.idempotency_key).toBe(sent.idempotency_key);
  });

  it("coalesces repeated save clicks while the first request is in flight", async () => {
    let finish!: (response: Response) => void;
    const fetcher = vi.fn(() => new Promise<Response>((resolve) => { finish = resolve; }));
    vi.stubGlobal("fetch", fetcher);
    const options = { method: "POST", body: JSON.stringify({ actual_bags: 100 }), queueOfflineOnFail: true };
    const first = apiFetch("/api/v1/operations/transactions", options);
    const second = apiFetch("/api/v1/operations/transactions", options);
    // Each call gets a response so the regression also finishes on the old implementation.
    finish(new Response(JSON.stringify({ id: 1 }), { headers: { "content-type": "application/json" } }));
    expect(fetcher).toHaveBeenCalledTimes(1);
    await Promise.all([first, second]);
  });

  it("formats field validation messages for a field operator", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: [{ loc: ["body", "actual_bags"], msg: "Must be a whole number" }] }), { status: 422, headers: { "content-type": "application/json" } })));
    await expect(apiFetch("/api/v1/operations/transactions", { method: "POST", body: "{}" })).rejects.toThrow("actual_bags");
  });
});
