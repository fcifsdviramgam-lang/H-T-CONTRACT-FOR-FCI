// @vitest-environment jsdom
import React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import App from "../App";
import { LabourManagementPage } from "../pages/LabourTruckPage";
import { apiFetch, downloadFile } from "../services/api";
import type { AuthUser, MasterBundle } from "../types";

vi.mock("../services/api", () => ({ apiFetch: vi.fn(), downloadFile: vi.fn(), getToken: () => "fixture-token", setToken: vi.fn(), syncOfflineQueue: vi.fn() }));
vi.mock("../pages/DashboardPage", () => ({ DashboardPage: () => <div>Dashboard</div> }));
const api = vi.mocked(apiFetch);
const masters: MasterBundle = {
  depots: [{ id: 1, code: "D1", name: "Test depot" }], sidings: [], godowns: [], commodities: [], contracts: [], activityTypes: [],
  contractors: [{ id: 2, code: "C2", name: "Test contractor" }, { id: 3, code: "C3", name: "Other contractor" }],
};
const user: AuthUser = { id: 1, username: "field", full_name: "Field", role: "FIELD_USER", role_name: "Field", status: "ACTIVE",
  must_change_password: false, module_permissions: ["labour"], preferred_language: "en", locations: [] };
const labourer = { id: 11, labour_code: "0007", full_name: "Test Worker", mobile_number: "09000000001", category: "HANDLING_LABOUR",
  joining_date: "2026-06-01", current_gang_id: 6, contractor_id: 2 };
const preview = { ready: 1, invalid: 0, imported: 0, rows: [{ row: 2, status: "ready", ...labourer, gang_code: "G6" }] };
let imported = false;
beforeEach(() => {
  imported = false; api.mockReset(); vi.mocked(downloadFile).mockReset(); localStorage.clear();
  api.mockImplementation(async (path, options) => {
    if (path === "/api/v1/auth/me") return user;
    const routes: Record<string, unknown> = {
      "/api/v1/masters/depots": masters.depots, "/api/v1/masters/contractors": masters.contractors,
      "/api/v1/masters/sidings": [], "/api/v1/masters/godowns": [], "/api/v1/masters/commodities": [],
      "/api/v1/masters/activity-types": [], "/api/v1/contracts": [], "/api/v1/labour/productivity": [],
    };
    if (path in routes) return routes[path];
    if (path === "/api/v1/labour/gangs") return [
      { id: 6, gang_code: "G6", gang_name: "Test gang", contractor_id: 2, assigned_depot_id: 1,
        availability_status: "AVAILABLE", total_labour_count: imported ? 1 : 0 },
      { id: 66, gang_code: "FOREIGN", gang_name: "Other gang", contractor_id: 3, availability_status: "AVAILABLE", total_labour_count: 0 },
    ];
    if (path === "/api/v1/labour/labourers") return imported ? [labourer] : [];
    if (path === "/api/v1/labour/labourers/import-excel") {
      if ((options?.body as FormData).get("preview") === "true") return preview;
      imported = true; return { ...preview, imported: 1 };
    }
    return [];
  });
});
afterEach(cleanup);

async function chooseWorkbook() {
  fireEvent.change(screen.getByLabelText("Import labour contractor"), { target: { value: "2" } });
  await screen.findByRole("option", { name: "G6 – Test gang" });
  expect(screen.queryByRole("option", { name: "FOREIGN – Other gang" })).toBeNull();
  fireEvent.change(screen.getByLabelText("Default labour gang"), { target: { value: "6" } });
  fireEvent.change(screen.getByLabelText("Labour workbook (.xlsx)"), { target: { files: [new File(["fixture"], "labour.xlsx")] } });
}

describe("Labour Management Excel upload", () => {
  it("previews and imports through the actual Labour tab and refreshes the labour register", async () => {
    render(<App />);
    fireEvent.click((await screen.findAllByRole("button", { name: "Labour Management" }))[0]);
    await screen.findByRole("heading", { name: "Upload labour details from Excel" });
    await chooseWorkbook();
    fireEvent.click(screen.getByRole("button", { name: "Preview Labour Sheet" }));
    const table = await screen.findByRole("table", { name: "Labour import preview" });
    expect(within(table).getByText("0007")).toBeTruthy();
    expect(within(table).getByText("09000000001")).toBeTruthy();
    expect(within(table).getByText("2026-06-01")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Import 1 Labourer" }));
    const register = screen.getByRole("table", { name: "Labour register" });
    await within(register).findByText("Test Worker");
    expect(within(register).getByText("G6")).toBeTruthy();
    expect(within(register).getByText("09000000001")).toBeTruthy();
    const requests = api.mock.calls.filter(([path]) => path === "/api/v1/labour/labourers/import-excel");
    expect(requests).toHaveLength(2);
    expect((requests[0][1]?.body as FormData).get("preview")).toBe("true");
    expect((requests[1][1]?.body as FormData).get("preview")).toBe("false");
    expect((requests[1][1]?.body as FormData).get("contractor_id")).toBe("2");
    expect((requests[1][1]?.body as FormData).get("gang_id")).toBe("6");
    expect((requests[1][1]?.body as FormData).get("file")).toBeInstanceOf(File);
  });

  it("blocks import on invalid rows and clears preview after contractor changes", async () => {
    const normal = api.getMockImplementation()!;
    api.mockImplementation(async (path, options) => path === "/api/v1/labour/labourers/import-excel"
      ? { ...preview, invalid: 1, rows: [{ row: 2, status: "invalid", detail: "Invalid mobile number" }] } : normal(path, options));
    render(<LabourManagementPage masters={masters} />);
    await chooseWorkbook();
    fireEvent.click(screen.getByRole("button", { name: "Preview Labour Sheet" }));
    const button = await screen.findByRole("button", { name: "Import 1 Labourer" });
    expect((button as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText("Invalid mobile number")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Import labour contractor"), { target: { value: "3" } });
    expect(screen.queryByRole("table", { name: "Labour import preview" })).toBeNull();
    expect((screen.getByLabelText("Default labour gang") as HTMLSelectElement).value).toBe("");
  });

  it("downloads the labour template", async () => {
    vi.mocked(downloadFile).mockResolvedValue(undefined);
    render(<LabourManagementPage masters={masters} />);
    fireEvent.click(screen.getByRole("button", { name: "Download labour template" }));
    await waitFor(() => expect(downloadFile).toHaveBeenCalledWith("/api/v1/labour/labourers/import-template", "fci-labour-import.xlsx"));
  });
});
