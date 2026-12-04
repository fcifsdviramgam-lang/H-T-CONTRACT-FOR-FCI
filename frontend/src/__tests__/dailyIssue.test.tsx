// @vitest-environment jsdom
import React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import App from "../App";
import { DailyIssuePage } from "../pages/DailyIssuePage";
import { apiFetch } from "../services/api";
import type { AuthUser, MasterBundle } from "../types";

vi.mock("../services/api", () => ({ apiFetch: vi.fn(), getToken: () => "fixture-token", setToken: vi.fn(),
  syncOfflineQueue: vi.fn(), downloadFile: vi.fn() }));
vi.mock("../pages/DashboardPage", () => ({ DashboardPage: () => <div>Dashboard</div> }));
const api = vi.mocked(apiFetch);
const day = new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
const masters: MasterBundle = {
  depots: [{ id: 1, code: "D1", name: "Daily depot" }], sidings: [], godowns: [],
  contractors: [{ id: 2, code: "C2", name: "Daily contractor" }],
  commodities: [{ id: 3, code: "WHT", name: "Wheat", default_bag_weight_kg: "50" }],
  contracts: [{ id: 4, contract_number: "FCI-DAILY", depot_id: 1, contractor_id: 2, contract_type: "HTC",
    commencement_date: "2000-01-01", expiry_date: "2099-12-31", default_gst_percent: "0", default_tds_percent: "0", rounding_rule: "NEAREST_PAISA" }], activityTypes: [],
};
const user: AuthUser = { id: 1, username: "field", full_name: "Field", role: "FIELD_USER", role_name: "Field", status: "ACTIVE",
  must_change_password: false, module_permissions: ["issue", "receipt"], preferred_language: "en", locations: [] };
const originalIssue = { id: 10, operation_number: "ISS-DAILY-10", operation_date: day, operation_kind: "ISSUE", depot_id: 1,
  depot_name: "Daily depot", contractor_id: 2, contract_number: "FCI-DAILY", commodity_name: "Wheat", actual_physical_bags: 0,
  is_locked: false, status: "DRAFT", reused: false };
let issue = { ...originalIssue };
let opened = false;
let loads: Array<{ id: number; transaction_code: string; actual_bags: number; gang_id: number; truck_id: number;
  gang_code: string; truck_number: string; activity_code: string; approval_status: string }> = [];
beforeEach(() => {
  issue = { ...originalIssue }; opened = false; loads = []; api.mockReset(); localStorage.clear();
  api.mockImplementation(async (path, options) => {
    if (path === "/api/v1/auth/me") return user;
    const routes: Record<string, unknown> = {
      "/api/v1/masters/depots": masters.depots, "/api/v1/masters/sidings": [], "/api/v1/masters/godowns": [],
      "/api/v1/masters/commodities": masters.commodities, "/api/v1/masters/contractors": masters.contractors,
      "/api/v1/contracts": masters.contracts, "/api/v1/masters/activity-types": [],
      "/api/v1/labour/gangs": [
        { id: 6, gang_code: "G6", gang_name: "Daily gang", contractor_id: 2, assigned_depot_id: 1, availability_status: "AVAILABLE" },
        { id: 66, gang_code: "OTHER", gang_name: "Other contractor gang", contractor_id: 99, assigned_depot_id: 1, availability_status: "AVAILABLE" }],
      "/api/v1/trucks": [
        { id: 7, registration_number: "GJ00DL0001", contractor_id: 2, status: "AVAILABLE" },
        { id: 77, registration_number: "OTHER-TRUCK", contractor_id: 99, status: "AVAILABLE" }],
    };
    if (path in routes) return routes[path];
    if (path === "/api/v1/operations/daily-issue") { opened = true; return issue; }
    if (path.startsWith("/api/v1/operations?operation_kind=ISSUE")) return opened && path.includes(`operation_date=${day}`) ? [issue] : [];
    if (path === "/api/v1/operations/10") return { ...issue, actual_physical_bags: loads.reduce((sum, row) => sum + row.actual_bags, 0) };
    if (path === "/api/v1/operations/10/transactions") return [...loads];
    if (path === "/api/v1/operations/10/issue-loads") {
      const body = JSON.parse(String(options?.body));
      loads.push({ id: loads.length + 1, transaction_code: "HTX-DAILY-1", actual_bags: body.bags_loaded,
        gang_id: body.gang_id, truck_id: body.truck_id, gang_code: "G6", truck_number: "GJ00DL0001",
        activity_code: "GODOWN_TO_TRUCK_LOADING", approval_status: "SUBMITTED" });
      return { bags_loaded: body.bags_loaded };
    }
    return [];
  });
});
afterEach(cleanup);

async function openDaily() {
  fireEvent.change(screen.getByLabelText("Daily issue contract"), { target: { value: "4" } });
  fireEvent.change(screen.getByLabelText("Commodity"), { target: { value: "3" } });
  fireEvent.click(screen.getByRole("button", { name: "Create / Open Daily Issue" }));
  await screen.findByRole("form", { name: "Record issue loading" });
}
function fillLoad() {
  fireEvent.change(screen.getByLabelText("Gang"), { target: { value: "6" } });
  fireEvent.change(screen.getByLabelText("Truck"), { target: { value: "7" } });
  fireEvent.change(screen.getByLabelText("Bags loaded"), { target: { value: "120" } });
}

describe("daily Issue screen", () => {
  it("uses the new screen from actual app navigation and saves actual loaded bags without uploads", async () => {
    opened = true;
    render(<App />);
    fireEvent.click((await screen.findAllByRole("button", { name: "Issue Operation" }))[0]);
    await screen.findByRole("heading", { name: "Daily Issue Operation" });
    expect(document.querySelector('input[type="file"]')).toBeNull();
    expect(screen.queryByRole("form", { name: "Open daily issue" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Create / Open Daily Issue" })).toBeNull();
    fireEvent.click(await screen.findByRole("button", { name: /ISS-DAILY-10/ }));
    await screen.findByRole("form", { name: "Record issue loading" });
    expect(document.querySelector('input[type="file"]')).toBeNull();
    expect(screen.queryByLabelText("Expected bags")).toBeNull();
    expect(screen.queryByText(/Railway Wagons/)).toBeNull();
    expect(screen.queryByRole("option", { name: /OTHER/ })).toBeNull();
    fillLoad();
    fireEvent.click(screen.getByRole("button", { name: "Save Loaded Bags" }));
    const table = screen.getByRole("table", { name: "Daily loading entries" });
    await within(table).findByText("HTX-DAILY-1");
    expect(within(table).getByText("120")).toBeTruthy();
    expect(within(table).getByText("G6")).toBeTruthy();
    expect(within(table).getByText("GJ00DL0001")).toBeTruthy();
    expect(within(table).getByText("SUBMITTED")).toBeTruthy();
    const creation = api.mock.calls.find(([path]) => path === "/api/v1/operations/daily-issue");
    expect(creation).toBeUndefined();
    const record = api.mock.calls.find(([path]) => path === "/api/v1/operations/10/issue-loads");
    expect(JSON.parse(String(record?.[1]?.body))).toMatchObject({ gang_id: 6, truck_id: 7, bags_loaded: 120 });
    expect(api.mock.calls.some(([path]) => path.includes("import"))).toBe(false);
    fireEvent.click(screen.getAllByRole("button", { name: "Receipt Operation" })[0]);
    await screen.findByText(/Select an operation created by your administrator/);
    expect(screen.queryByLabelText("Dispatch sheet")).toBeNull();
  });

  it("retries the same loaded entry with the same key after a connection failure", async () => {
    opened = true;
    const normal = api.getMockImplementation()!;
    let attempt = 0;
    api.mockImplementation(async (path, options) => {
      if (path === "/api/v1/operations/10/issue-loads" && attempt++ === 0) throw new Error("Connection interrupted");
      return normal(path, options);
    });
    render(<DailyIssuePage user={user} masters={masters} onRefreshMasters={vi.fn().mockResolvedValue(undefined)} />);
    fireEvent.click(await screen.findByRole("button", { name: /ISS-DAILY-10/ }));
    await screen.findByRole("form", { name: "Record issue loading" }); fillLoad();
    fireEvent.click(screen.getByRole("button", { name: "Save Loaded Bags" }));
    await screen.findByText("Connection interrupted");
    expect((screen.getByLabelText("Bags loaded") as HTMLInputElement).value).toBe("120");
    fireEvent.click(screen.getByRole("button", { name: "Save Loaded Bags" }));
    await within(screen.getByRole("table", { name: "Daily loading entries" })).findByText("HTX-DAILY-1");
    const keys = api.mock.calls.filter(([path]) => path.endsWith("/issue-loads"))
      .map(([, options]) => JSON.parse(String(options?.body)).idempotency_key);
    expect(keys).toHaveLength(2); expect(keys[0]).toBeTruthy(); expect(keys[0]).toBe(keys[1]);
    expect(loads).toHaveLength(1);
  });

  it("opens the existing daily operation and clears its workspace when the date changes", async () => {
    issue.reused = true;
    render(<DailyIssuePage user={{ ...user, role: "ADMIN" }} masters={masters} onRefreshMasters={vi.fn().mockResolvedValue(undefined)} />);
    await openDaily();
    expect(screen.getByText(/Opened ISS-DAILY-10/)).toBeTruthy();
    const creation = api.mock.calls.find(([path]) => path === "/api/v1/operations/daily-issue");
    expect(JSON.parse(String(creation?.[1]?.body))).toEqual({ operation_date: day, depot_id: 1, contract_id: 4, commodity_id: 3 });
    const tomorrow = new Date(day + "T00:00:00Z"); tomorrow.setUTCDate(tomorrow.getUTCDate() + 1);
    const nextDay = tomorrow.toISOString().slice(0, 10);
    fireEvent.change(screen.getByLabelText("Issue date (IST)"), { target: { value: nextDay } });
    await waitFor(() => expect(api.mock.calls.some(([path]) => path.endsWith(`operation_date=${nextDay}`))).toBe(true));
    expect(screen.queryByRole("form", { name: "Record issue loading" })).toBeNull();
  });

  it("prevents loading into an approved or locked daily operation", async () => {
    issue.is_locked = true; issue.status = "APPROVED"; opened = true;
    render(<DailyIssuePage user={user} masters={masters} onRefreshMasters={vi.fn().mockResolvedValue(undefined)} />);
    fireEvent.click(await screen.findByRole("button", { name: /ISS-DAILY-10/ }));
    await screen.findByRole("form", { name: "Record issue loading" });
    expect((screen.getByLabelText("Gang").closest("fieldset") as HTMLFieldSetElement).disabled).toBe(true);
    expect(screen.getByText(/This issue is locked/)).toBeTruthy();
  });
});
