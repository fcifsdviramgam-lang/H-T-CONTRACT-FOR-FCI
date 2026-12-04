// @vitest-environment jsdom
import React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { TransactionCorrectionForm } from "../components/TransactionCorrectionForm";
import { LegacyOfflineReview } from "../components/LegacyOfflineReview";
import { apiFetch } from "../services/api";
import { getLegacyOfflineQueue, getOfflineQueue } from "../services/offlineQueue";

vi.mock("../services/api", () => ({ apiFetch: vi.fn() }));
const api = vi.mocked(apiFetch);
beforeEach(() => { api.mockReset(); localStorage.clear(); });
afterEach(cleanup);

describe("administrator review controls", () => {
  it("lets an administrator select an older stock entry and submit an auditable correction", async () => {
    api.mockImplementation(async (path) => path.endsWith("/stock-entries") ? { entries: [{ id: 12, bags: 100,
      weight_mt: "5.0000", recorded_by: "Original worker", created_at: "2026-12-04T10:00:00" }] } : {});
    const saved = vi.fn().mockResolvedValue(undefined);
    render(<TransactionCorrectionForm transaction={{ id: 7, transaction_code: "HTX-7", actual_bags: 100, weight_mt: "5.0000",
      is_physical_stock_event: true }} onSaved={saved} onClose={vi.fn()} />);
    await screen.findByRole("option", { name: /Entry #12/ });
    fireEvent.change(screen.getByLabelText("Matching stock entry"), { target: { value: "12" } });
    fireEvent.change(screen.getByLabelText("Corrected bags"), { target: { value: "90" } });
    fireEvent.change(screen.getByLabelText("Reason for correction"), { target: { value: "Matched tally against original stock register" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Authorized Correction" }));
    await waitFor(() => expect(saved).toHaveBeenCalledOnce());
    const request = api.mock.calls.find(([path]) => path.endsWith("/authorize-correction"));
    expect(JSON.parse(String(request?.[1]?.body))).toEqual({ actual_bags: 90, physical_entry_id: 12,
      remarks: "", reason: "Matched tally against original stock register" });
  });

  it("keeps recorded weight for a remarks-only correction and does not link internal work to stock", async () => {
    api.mockResolvedValue({});
    const saved = vi.fn().mockResolvedValue(undefined);
    render(<TransactionCorrectionForm transaction={{ id: 8, transaction_code: "HTX-8", actual_bags: 100, weight_mt: "5.1234",
      is_physical_stock_event: false }} onSaved={saved} onClose={vi.fn()} />);
    expect(screen.queryByLabelText("Matching stock entry")).toBeNull();
    fireEvent.change(screen.getByLabelText("Correction remarks"), { target: { value: "Corrected handling note" } });
    fireEvent.change(screen.getByLabelText("Reason for correction"), { target: { value: "Corrected remarks after review" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Authorized Correction" }));
    await waitFor(() => expect(saved).toHaveBeenCalledOnce());
    expect(api).toHaveBeenCalledTimes(1);
    expect(JSON.parse(String(api.mock.calls[0][1]?.body))).toMatchObject({ actual_bags: 100, weight_mt: "5.1234" });
  });

  it("assigns an older offline draft to its original account without posting work", async () => {
    localStorage.setItem("fci_ht_offline_queue_v1", JSON.stringify([{ id: "older-request-key", endpoint: "/api/v1/operations/transactions",
      method: "POST", payload: { actual_bags: 50, operation_id: 10, idempotency_key: "older-request-key" }, label: "Older receipt draft", createdAt: "2026-12-04" }]));
    api.mockResolvedValue([{ id: 5, username: "original-worker", full_name: "Original worker" }]);
    const changed = vi.fn();
    render(<LegacyOfflineReview onChanged={changed} onClose={vi.fn()} />);
    await screen.findByRole("option", { name: /original-worker/ });
    fireEvent.change(screen.getByLabelText("Original account for older-request-key"), { target: { value: "5" } });
    fireEvent.click(screen.getByRole("button", { name: "Assign draft owner" }));
    expect(changed).toHaveBeenCalledOnce();
    expect(getLegacyOfflineQueue()).toHaveLength(0);
    expect(getOfflineQueue("5")[0].payload).toEqual({ actual_bags: 50, operation_id: 10, idempotency_key: "older-request-key" });
    expect(api.mock.calls).toHaveLength(1);
    expect(api.mock.calls[0][0]).toBe("/api/v1/users");
  });
});
