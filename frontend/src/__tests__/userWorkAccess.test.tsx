// @vitest-environment jsdom
import React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import App from "../App";
import { UserManagementPage } from "../pages/AdminGovernancePage";
import { apiFetch } from "../services/api";
import type { AuthUser, MasterBundle } from "../types";

vi.mock("../services/api", () => ({ apiFetch: vi.fn(), getToken: () => "test-token", setToken: vi.fn(),
  syncOfflineQueue: vi.fn(), downloadFile: vi.fn() }));
vi.mock("../pages/DashboardPage", () => ({ DashboardPage: () => <div>Work dashboard</div> }));
const api = vi.mocked(apiFetch);
const masters: MasterBundle = { depots: [{ id: 1, code: "D1", name: "Assigned depot" }], sidings: [], godowns: [],
  contractors: [{ id: 2, code: "C2", name: "Contractor" }],
  commodities: [{ id: 3, code: "RICE", name: "Rice", default_bag_weight_kg: "50" }], contracts: [], activityTypes: [{ id: 8, code: "GODOWN_TO_TRUCK_LOADING", name: "Truck loading", category: "ISSUE", is_composite: false }] };
const day = new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
const issue = { id: 10, operation_number: "ISS-ADMIN-10", operation_date: day, operation_kind: "ISSUE", depot_id: 1,
  depot_name: "Assigned depot", contractor_id: 2, contract_number: "ADMIN-CONTRACT", commodity_name: "Rice",
  actual_physical_bags: 0, is_locked: false, status: "IN_PROGRESS" };
let fieldUser: AuthUser;

beforeEach(() => {
  fieldUser = { id: 5, username: "worker", full_name: "Worker", role: "FIELD_USER", role_name: "Field User",
    status: "ACTIVE", must_change_password: false, module_permissions: [], preferred_language: "en", locations: [{ id: 1, depot_id: 1 }] };
  api.mockReset(); localStorage.clear();
  api.mockImplementation(async (path, options) => {
    const routes: Record<string, unknown> = {
      "/api/v1/masters/depots": masters.depots, "/api/v1/masters/sidings": [], "/api/v1/masters/godowns": [],
      "/api/v1/masters/commodities": masters.commodities, "/api/v1/masters/contractors": masters.contractors,
      "/api/v1/contracts": [], "/api/v1/masters/activity-types": masters.activityTypes,
      "/api/v1/labour/gangs": [{ id: 6, gang_code: "G6", gang_name: "Work gang", contractor_id: 2, assigned_depot_id: 1, availability_status: "AVAILABLE" }],
      "/api/v1/trucks": [{ id: 7, registration_number: "GJ00WR0001", contractor_id: 2, status: "AVAILABLE" }],
    };
    if (path in routes) return routes[path];
    if (path === "/api/v1/auth/me") return { ...fieldUser };
    if (path === "/api/v1/users") return [{ ...fieldUser }];
    if (path === "/api/v1/users/5" && options?.method === "PATCH") {
      fieldUser = { ...fieldUser, ...JSON.parse(String(options.body)) }; return { ...fieldUser };
    }
    if (path.startsWith("/api/v1/operations?operation_kind=ISSUE")) return [issue];
    if (path === "/api/v1/operations/10") return issue;
    return [];
  });
});
afterEach(cleanup);

describe("user work access", () => {
  it("keeps contracts available when an unrelated master request fails, and retains them during a failed refresh", async () => {
    fieldUser = { ...fieldUser, role: "ADMIN", role_name: "Administrator" };
    const original = api.getMockImplementation()!;
    let contractsUnavailable = false;
    api.mockImplementation(async (path, options) => {
      if (path === "/api/v1/masters/sidings") throw new Error("Siding service unavailable");
      if (path === "/api/v1/contracts") {
        if (contractsUnavailable) throw new Error("Contract service unavailable");
        return [{ id: 12, contract_number: "NEW-CONTRACT-12", contractor_id: 2, depot_id: 1,
          is_active: true, commencement_date: day, expiry_date: "2027-12-31" }];
      }
      return original(path, options);
    });
    render(<App />);
    await screen.findByText("Work dashboard");
    expect(screen.getByText(/sidings.*could not be refreshed|could not be refreshed: sidings/i)).toBeTruthy();
    for (const tab of ["Receipt Operation", "Issue Operation", "Workslip Management", "Bill Management"]) {
      fireEvent.click(screen.getAllByRole("button", { name: tab })[0]);
      expect(await screen.findByRole("option", { name: /NEW-CONTRACT-12/ })).toBeTruthy();
    }
    fireEvent.click(screen.getAllByRole("button", { name: "Contracts & Rates" })[0]);
    expect(await screen.findByRole("option", { name: "NEW-CONTRACT-12" })).toBeTruthy();
    contractsUnavailable = true;
    fireEvent.click(screen.getAllByRole("button", { name: "Refresh access" })[0]);
    await screen.findByText(/could not be refreshed: sidings, contracts/i);
    expect(screen.getByRole("option", { name: "NEW-CONTRACT-12" })).toBeTruthy();
  });

  it("lets an administrator restore missing work functions while retaining assigned depots", async () => {
    render(<UserManagementPage masters={masters} />);
    fireEvent.click(await screen.findByRole("button", { name: "Edit work access" }));
    const editor = screen.getByRole("form", { name: "Edit user work access" });
    expect((within(editor).getByLabelText("Assigned depot") as HTMLInputElement).checked).toBe(true);
    for (const name of ["Receipt Operation", "Issue Operation", "Labour Management", "Truck Management"]) {
      fireEvent.click(within(editor).getByLabelText(name));
    }
    fireEvent.click(within(editor).getByRole("button", { name: "Save work access" }));
    await screen.findByText(/Work access updated for worker/);
    expect(fieldUser.module_permissions).toEqual(["receipt", "issue", "labour", "truck"]);
    expect(fieldUser.locations).toEqual([{ depot_id: 1 }]);
    expect(screen.getByRole("table").textContent).toContain("Receipt Operation, Issue Operation, Labour Management, Truck Management");
  });

  it("refreshes a field session to show enabled work and open an administrator-created movement", async () => {
    render(<App />);
    await screen.findByText("Work dashboard");
    expect(screen.getByText(/No work functions are enabled for your account/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Issue Operation" })).toBeNull();
    fieldUser = { ...fieldUser, module_permissions: ["receipt", "issue", "labour", "truck"] };
    fireEvent.click(screen.getByRole("button", { name: "Refresh access" }));
    fireEvent.click((await screen.findAllByRole("button", { name: "Issue Operation" }))[0]);
    expect(screen.queryByText(/No work functions are enabled for your account/)).toBeNull();
    fireEvent.click(await screen.findByRole("button", { name: /ISS-ADMIN-10/ }));
    await screen.findByRole("form", { name: "Allot issue gang and truck" });
    expect((screen.getByLabelText("Allotted bags").closest("fieldset") as HTMLFieldSetElement).disabled).toBe(false);
    expect(screen.queryByRole("form", { name: "Open daily issue" })).toBeNull();
    expect(api.mock.calls.some(([path, options]) => path === "/api/v1/operations/daily-issue" && options?.method === "POST")).toBe(false);
    fieldUser = { ...fieldUser, module_permissions: ["labour"] };
    fireEvent.click(screen.getByRole("button", { name: "Refresh access" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Issue Operation" })).toBeNull());
    expect(screen.queryByRole("form", { name: "Allot issue gang and truck" })).toBeNull();
    expect(screen.getByText("Work dashboard")).toBeTruthy();
  });
});
