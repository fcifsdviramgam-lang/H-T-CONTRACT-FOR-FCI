// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { apiFetch, syncOfflineQueue } from '../services/api';
import { getOfflineQueue, setOfflineOwner } from '../services/offlineQueue';

beforeEach(() => { localStorage.clear(); setOfflineOwner(1); });
afterEach(() => { vi.unstubAllGlobals(); });

describe('safe request recovery', () => {
  it('uses the original key when retrying an ambiguous network failure', async () => {
    let original = '';
    const fetcher = vi.fn<(url: unknown, options: RequestInit) => Promise<Response>>(async (_url, options) => {
      original = JSON.parse(String(options.body)).idempotency_key;
      throw new TypeError('Synthetic lost connection after send');
    });
    vi.stubGlobal('fetch', fetcher);
    await expect(apiFetch('/api/v1/operations/transactions', { method: 'POST', body: JSON.stringify({ actual_bags: 10 }), queueOfflineOnFail: true })).resolves.toEqual({ queuedOffline: true });
    expect(original).toBeTruthy();
    expect(getOfflineQueue()[0].payload.idempotency_key).toBe(original);
    fetcher.mockImplementation(async (_url, options) => {
      expect(JSON.parse(String(options.body)).idempotency_key).toBe(original);
      return new Response('{}', { status: 200, headers: { 'content-type': 'application/json' } });
    });
    expect((await syncOfflineQueue()).synced).toBe(1);
    expect(getOfflineQueue()).toEqual([]);
  });

  it('shows server validation details without placing invalid entries in the queue', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ detail: [{ loc: ['body', 'actual_bags'], msg: 'Must be a whole number' }] }), { status: 422, headers: { 'content-type': 'application/json' } })));
    await expect(apiFetch('/api/v1/operations/transactions', { method: 'POST', body: '{}', queueOfflineOnFail: true })).rejects.toThrow('actual_bags: Must be a whole number');
    expect(getOfflineQueue()).toEqual([]);
  });
});
