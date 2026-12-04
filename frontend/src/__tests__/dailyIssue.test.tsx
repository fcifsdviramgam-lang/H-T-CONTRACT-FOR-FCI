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
    commencement_date: "2000-01-01", expiry_date: "2099-12-31", default_gst_percent: "0", default_tds_percent: "0", rounding_rule: "NEAREST_PAISA" }], activityTypes: [{ id: 8, code: "GODOWN_TO_TRUCK_LOADING", name: "Truck loading", category: "ISSUE", is_composite: false }],
};
const user: AuthUser = { id: 1, username: "field", full_name: "Field", role: "FIELD_USER", role_name: "Field", status: "ACTIVE",
  must_change_password: false, module_permissions: ["issue", "receipt"], preferred_language: "en", locations: [] };
const originalIssue = { id: 10, operation_number: "ISS-DAILY-10", operation_date: day, operation_kind: "ISSUE", depot_id: 1,
  depot_name: "Daily depot", contractor_id: 2, contract_number: "FCI-DAILY", commodity_name: "Wheat", actual_physical_bags: 0,
  is_locked: false, status: "DRAFT", reused: false };
let issue = { ...originalIssue };
let opened = false;
let allotments: Array<{ id: number; gang_code: string; truck_number: string; wagon_number: string; handling_activity: string; activity_code: string; planned_bags: number; actual_bags: number; status: string }> = [];
let loads: Array<{ id: number; transaction_code: string; actual_bags: number; gang_id: number; truck_id: number;
  gang_code: string; truck_number: string; activity_code: string; approval_status: string }> = [];
beforeEach(() => {
  issue = { ...originalIssue }; opened = false; loads = []; allotments = []; api.mockReset(); localStorage.clear();
  api.mockImplementation(async (path, options) => {
    if (path === "/api/v1/auth/me") return user;
    const routes: Record<string, unknown> = {
      "/api/v1/masters/depots": masters.depots, "/api/v1/masters/sidings": [], "/api/v1/masters/godowns": [],
      "/api/v1/masters/commodities": masters.commodities, "/api/v1/masters/contractors": masters.contractors,
      "/api/v1/contracts": masters.contracts, "/api/v1/masters/activity-types": masters.activityTypes,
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
    if (path === "/api/v1/operations/10/live-monitor") return [...allotments];
    if (path === "/api/v1/operations/10/issue-truck-assignments") {
      const body = JSON.parse(String(options?.body));
      allotments.push({ id: 20, gang_code: "G6", truck_number: "GJ00DL0001", wagon_number: "-",
        handling_activity: "Truck loading", activity_code: "GODOWN_TO_TRUCK_LOADING", planned_bags: body.planned_bags,
        actual_bags: 0, status: "IN_PROGRESS" });
      return { created_assignment_ids: [20] };
    }
    if (path === "/api/v1/operations/allocations/20/issue-work") {
      const body = JSON.parse(String(options?.body));
      allotments = allotments.map((row) => ({ ...row, actual_bags: body.actual_bags, status: "COMPLETED" }));
      loads.push({ id: loads.length + 1, transaction_code: "HTX-DAILY-1", actual_bags: body.actual_bags,
        gang_id: 6, truck_id: 7, gang_code: "G6", truck_number: "GJ00DL0001",
        activity_code: "GODOWN_TO_TRUCK_LOADING", approval_status: "SUBMITTED" });
      return { actual_bags: body.actual_bags };
    }
    if (path === "/api/v1/operations/allocations/20/cancel") {
      allotments = allotments.map((row) => ({ ...row, status: "CANCELLED" }));
      return { id: 20, status: "CANCELLED" };
    }
    return [];
  });
});
afterEach(cleanup);

async function openDaily() {
  fireEvent.change(screen.getByLabelText("Daily issue contract"), { target: { value: "4" } });
  fireEvent.change(screen.getByLabelText("Commodity"), { target: { value: "3" } });
  fireEvent.click(screen.getByRole("button", { name: "Create / Open Daily Issue" }));
  await screen.findByRole("form", { name: "Allot issue gang and truck" });
}
function fillAllotment() {
  fireEvent.change(screen.getByLabelText("Gang"), { target: { value: "6" } });
  fireEvent.change(screen.getByLabelText("Truck"), { target: { value: "7" } });
  fireEvent.change(screen.getByLabelText("Allotted bags"), { target: { value: "120" } });
}

async function allotAndOpenActual() {
  fillAllotment();
  fireEvent.click(screen.getByRole("button", { name: "Allot Gang and Truck" }));
  fireEvent.click(await screen.findByRole("button", { name: "Record actual loading" }));
  await screen.findByRole("form", { name: "Record issue loading" });
}

describe("daily Issue screen", () => {
  it("blocks approval of unfinished work and lets an unused allotment be cancelled with a reason", async () => {
    opened = true;
    loads.push({ id: 99, transaction_code: "HTX-EARLIER", actual_bags: 10, gang_id: 6, truck_id: 7,
      gang_code: "G6", truck_number: "GJ00DL0001", activity_code: "GODOWN_TO_TRUCK_LOADING", approval_status: "SUBMITTED" });
    render(<DailyIssuePage user={{ ...user, role: "ADMIN" }} masters={masters} onRefreshMasters={vi.fn().mockResolvedValue(undefined)} />);
    fireEvent.click(await screen.findByRole("button", { name: /ISS-DAILY-10/ }));
    await screen.findByRole("form", { name: "Allot issue gang and truck" });
    fillAllotment(); fireEvent.click(screen.getByRole("button", { name: "Allot Gang and Truck" }));
    const cancel = await screen.findByRole("button", { name: "Cancel allotment" });
    expect((screen.getByRole("button", { name: "Approve Day" }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(cancel);
    fireEvent.change(screen.getByLabelText("Cancellation reason"), { target: { value: "Truck changed before loading" } });
    fireEvent.click(screen.getByRole("button", { name: "Cancel this allotment" }));
    await screen.findByText("Unused allotment cancelled. No stock was changed.");
    expect(screen.getByText("CANCELLED")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Approve Day" }) as HTMLButtonElement).disabled).toBe(false);
    expect(loads).toHaveLength(1);
    const request = api.mock.calls.find(([path]) => path.endsWith("/20/cancel"));
    expect(JSON.parse(String(request?.[1]?.body))).toEqual({ reason: "Truck changed before loading" });
  });
  it("allots gang, truck and planned bags, then records actual loading through app navigation", async () => {
    opened = true;
    render(<App />);
    fireEvent.click((await screen.findAllByRole("button", { name: "Issue Operation" }))[0]);
    await screen.findByRole("heading", { name: "Daily Issue Operation" });
    expect(document.querySelector('input[type="file"]')).toBeNull();
    expect(screen.queryByRole("form", { name: "Open daily issue" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Create / Open Daily Issue" })).toBeNull();
    fireEvent.click(await screen.findByRole("button", { name: /ISS-DAILY-10/ }));
    await screen.findByRole("form", { name: "Allot issue gang and truck" });
    expect(document.querySelector('input[type="file"]')).toBeNull();
    expect(screen.queryByLabelText("Expected bags")).toBeNull();
    expect(screen.queryByText(/Railway Wagons/)).toBeNull();
    expect(screen.queryByRole("option", { name: /OTHER/ })).toBeNull();
    fillAllotment();
    fireEvent.click(screen.getByRole("button", { name: "Allot Gang and Truck" }));
    const recordActual = await screen.findByRole("button", { name: "Record actual loading" });
    expect(loads).toHaveLength(0);
    expect(allotments[0]).toMatchObject({ planned_bags: 120, actual_bags: 0, status: "IN_PROGRESS" });
    fireEvent.click(recordActual);
    fireEvent.change(screen.getByLabelText("Actual bags loaded"), { target: { value: "110" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Actual Loading" }));
    const table = screen.getByRole("table", { name: "Daily loading entries" });
    await within(table).findByText("HTX-DAILY-1");
    expect(within(table).getByText("110")).toBeTruthy();
    expect(within(table).getByText("G6")).toBeTruthy();
    expect(within(table).getByText("GJ00DL0001")).toBeTruthy();
    expect(within(table).getByText("SUBMITTED")).toBeTruthy();
    const creation = api.mock.calls.find(([path]) => path === "/api/v1/operations/daily-issue");
    expect(creation).toBeUndefined();
    const allotted = api.mock.calls.find(([path]) => path === "/api/v1/operations/10/issue-truck-assignments");
    expect(JSON.parse(String(allotted?.[1]?.body))).toEqual({ gang_id: 6, truck_id: 7, planned_bags: 120, activity_type_id: 8 });
    const record = api.mock.calls.find(([path]) => path === "/api/v1/operations/allocations/20/issue-work");
    expect(JSON.parse(String(record?.[1]?.body))).toMatchObject({ actual_bags: 110, work_date: day });
    expect(api.mock.calls.some(([path]) => path.endsWith("/issue-loads"))).toBe(false);
    expect(api.mock.calls.some(([path]) => path.includes("import"))).toBe(false);
    fireEvent.click(screen.getAllByRole("button", { name: "Receipt Operation" })[0]);
    await screen.findByText(/Select an operation created by your administrator/);
    expect(screen.queryByLabelText("Dispatch sheet")).toBeNull();
  });

  it("retries actual loading against the same allotment after a connection failure", async () => {
    opened = true;
    const normal = api.getMockImplementation()!;
    let attempt = 0;
    api.mockImplementation(async (path, options) => {
      if (path === "/api/v1/operations/allocations/20/issue-work" && attempt++ === 0) throw new Error("Connection interrupted");
      return normal(path, options);
    });
    render(<DailyIssuePage user={user} masters={masters} onRefreshMasters={vi.fn().mockResolvedValue(undefined)} />);
    fireEvent.click(await screen.findByRole("button", { name: /ISS-DAILY-10/ }));
    await screen.findByRole("form", { name: "Allot issue gang and truck" });
    await allotAndOpenActual();
    fireEvent.change(screen.getByLabelText("Actual bags loaded"), { target: { value: "120" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Actual Loading" }));
    await screen.findByText("Connection interrupted");
    expect((screen.getByLabelText("Actual bags loaded") as HTMLInputElement).value).toBe("120");
    fireEvent.click(screen.getByRole("button", { name: "Save Actual Loading" }));
    await within(screen.getByRole("table", { name: "Daily loading entries" })).findByText("HTX-DAILY-1");
    const saves = api.mock.calls.filter(([path]) => path.endsWith("/issue-work"));
    expect(saves).toHaveLength(2); expect(saves[0]).toEqual(saves[1]);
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
    expect(screen.queryByRole("form", { name: "Allot issue gang and truck" })).toBeNull();
  });

  it("prevents loading into an approved or locked daily operation", async () => {
    issue.is_locked = true; issue.status = "APPROVED"; opened = true;
    render(<DailyIssuePage user={user} masters={masters} onRefreshMasters={vi.fn().mockResolvedValue(undefined)} />);
    fireEvent.click(await screen.findByRole("button", { name: /ISS-DAILY-10/ }));
    await screen.findByRole("form", { name: "Allot issue gang and truck" });
    expect((screen.getByLabelText("Gang").closest("fieldset") as HTMLFieldSetElement).disabled).toBe(true);
    expect(screen.getByText(/This issue is locked/)).toBeTruthy();
  });
});
