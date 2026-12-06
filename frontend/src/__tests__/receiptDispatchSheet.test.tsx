// @vitest-environment jsdom
import React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { OperationsPage } from "../pages/OperationsPage";
import { ReceiptWagonAssignment } from "../components/ReceiptWagonAssignment";
import { ReceiptGangWorkDone } from "../components/ReceiptGangWorkDone";
import { WagonExcelImport } from "../components/WagonExcelImport";
import { apiFetch } from "../services/api";
import type { AuthUser, MasterBundle } from "../types";

vi.mock("../services/api", () => ({ apiFetch: vi.fn(), downloadFile: vi.fn() }));
const api = vi.mocked(apiFetch);
const masters: MasterBundle = {
  depots: [{ id: 1, code: "DEP", name: "Receipt depot" }], sidings: [], godowns: [],
  contractors: [{ id: 2, code: "CTR", name: "Receipt contractor" }],
  commodities: [{ id: 3, code: "WHT", name: "Wheat", default_bag_weight_kg: "50" }],
  contracts: [{ id: 4, contract_number: "FCI-4", depot_id: 1, contractor_id: 2, contract_type: "HTC",
    commencement_date: "2000-01-01", expiry_date: "2099-12-31", default_gst_percent: "0", default_tds_percent: "0", rounding_rule: "NEAREST_PAISA" }],
  activityTypes: [{ id: 5, code: "DIRECT_WAGON_TO_TRUCK", name: "Direct loading", category: "RECEIPT", is_composite: true }],
};
const user: AuthUser = { id: 1, username: "field", full_name: "Field", role: "FIELD_USER", role_name: "Field",
  status: "ACTIVE", must_change_password: false, module_permissions: ["receipt"], preferred_language: "en", locations: [] };
const wagon = { id: 11, wagon_number: "00123456789", expected_bags: 120, expected_weight_mt: "6.6667", balance_bags: 120 };
const preview = { ready: 1, invalid: 0, total_bags: 120, total_weight_mt: "6.6667", rows: [{ row: 2, status: "ready", ...wagon }] };
const operation = { id: 10, operation_number: "RCP-10", operation_kind: "RECEIPT", contractor_id: 2, depot_id: 1,
  commodity_id: 3, is_locked: false, expected_bags: 120, planned_wagons: 1, expected_weight_mt: "6.6667", status: "DRAFT", rakes: [] };

beforeEach(() => {
  api.mockReset();
  localStorage.clear();
  api.mockImplementation(async (path) => {
    if (path === "/api/v1/operations/dispatch-sheet/preview") return preview;
    if (path === "/api/v1/operations/receipt-with-dispatch-sheet" || path === "/api/v1/operations/10") return operation;
    if (path === "/api/v1/operations/10/wagons") return [wagon];
    return [];
  });
});
afterEach(cleanup);

function receiptPage() {
  render(<OperationsPage kind="RECEIPT" user={{ ...user, role: "ADMIN" }} masters={masters} lang="en" onOfflineQueued={vi.fn()} onRefreshMasters={vi.fn().mockResolvedValue(undefined)} />);
  fireEvent.change(screen.getByLabelText("Contract"), { target: { value: "4" } });
  fireEvent.change(screen.getByLabelText("Commodity"), { target: { value: "3" } });
}
async function upload() {
  fireEvent.change(screen.getByLabelText("Dispatch sheet"), { target: { files: [new File(["fixture"], "dispatch.xlsx")] } });
  expect((screen.getByRole("button", { name: "Create Receipt with Dispatch Sheet" }) as HTMLButtonElement).disabled).toBe(true);
  fireEvent.click(screen.getByRole("button", { name: "Preview dispatch sheet" }));
  await screen.findByRole("table", { name: "Dispatch sheet preview" });
}

describe("receipt dispatch sheet", () => {
  it("keeps the receipt open and reloads unavailable gang and truck lists without losing selection", async () => {
    const normal = api.getMockImplementation()!;
    let listsReady = false;
    api.mockImplementation(async (path, options) => {
      if (path === "/api/v1/operations?operation_kind=RECEIPT") return [operation];
      if (path === "/api/v1/labour/gangs") {
        if (!listsReady) throw new Error("Gang list unavailable");
        return [{ id: 6, gang_code: "G6", gang_name: "Receipt gang", contractor_id: 2, assigned_depot_id: 1, availability_status: "AVAILABLE" }];
      }
      if (path === "/api/v1/trucks") {
        if (!listsReady) throw new Error("Truck list unavailable");
        return [{ id: 7, registration_number: "GJ00DS0001", contractor_id: 2, status: "AVAILABLE" }];
      }
      return normal(path, options);
    });
    render(<OperationsPage kind="RECEIPT" user={user} masters={masters} lang="en" onOfflineQueued={vi.fn()} onRefreshMasters={vi.fn().mockResolvedValue(undefined)} />);
    fireEvent.click(await screen.findByRole("button", { name: /RCP-10/ }));
    const allocation = await screen.findByRole("form", { name: "Assign gang to receipt wagon" });
    await screen.findByText(/gang and truck lists could not load/);
    expect((within(allocation).getByLabelText("Wagon") as HTMLSelectElement).matches(":disabled")).toBe(true);
    listsReady = true;
    fireEvent.click(screen.getByRole("button", { name: "Retry gang and truck lists" }));
    await within(allocation).findByRole("option", { name: /Receipt gang/ });
    expect(api.mock.calls.filter(([path]) => path === "/api/v1/operations/10")).toHaveLength(1);
    fireEvent.change(within(allocation).getByLabelText("Work"), { target: { value: "DIRECT_WAGON_TO_TRUCK" } });
    expect(within(allocation).getByRole("option", { name: "GJ00DS0001" })).toBeTruthy();
    expect(screen.queryByText(/gang and truck lists could not load/)).toBeNull();
  });

  it("lets a field user allot wagon work, then record the gang's actual work without creating a movement", async () => {
    const normal = api.getMockImplementation()!;
    const day = new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
    let rows: any[] = [], entries: any[] = [];
    api.mockImplementation(async (path, options) => {
      if (path.startsWith("/api/v1/operations?operation_kind=RECEIPT")) return [operation];
      if (path === "/api/v1/operations/10") return { ...operation, operation_date: day };
      if (path === "/api/v1/labour/gangs") return [{ id: 6, gang_code: "G6", gang_name: "Receipt gang", contractor_id: 2, assigned_depot_id: 1, availability_status: "AVAILABLE" }];
      if (path === "/api/v1/trucks") return [{ id: 7, registration_number: "GJ00DS0001", contractor_id: 2, status: "AVAILABLE" }];
      if (path === "/api/v1/operations/10/live-monitor") return [...rows];
      if (path === "/api/v1/operations/10/transactions") return [...entries];
      if (path === "/api/v1/operations/10/receipt-wagon-assignments") {
        const body = JSON.parse(String(options?.body));
        rows = [{ id: 20, wagon_number: wagon.wagon_number, gang_code: "G6", handling_activity: "Direct loading",
          activity_code: "DIRECT_WAGON_TO_TRUCK", planned_bags: body.planned_bags, actual_bags: 0, balance_bags: body.planned_bags, status: "IN_PROGRESS" }];
        return { created_assignment_ids: [20] };
      }
      if (path === "/api/v1/operations/allocations/20/receipt-work") {
        const body = JSON.parse(String(options?.body));
        rows = rows.map((row) => ({ ...row, status: "COMPLETED", actual_bags: body.actual_bags, balance_bags: row.planned_bags - body.actual_bags }));
        entries = [{ id: 30, transaction_code: "HTX-GANG-WORK", actual_bags: body.actual_bags, activity_name: "Direct loading", approval_status: "SUBMITTED" }];
        return { transaction_code: "HTX-GANG-WORK" };
      }
      return normal(path, options);
    });
    render(<OperationsPage kind="RECEIPT" user={user} masters={masters} lang="en" onOfflineQueued={vi.fn()} onRefreshMasters={vi.fn().mockResolvedValue(undefined)} />);
    fireEvent.click(await screen.findByRole("button", { name: /RCP-10/ }));
    const allocation = await screen.findByRole("form", { name: "Assign gang to receipt wagon" });
    fireEvent.change(within(allocation).getByLabelText("Wagon"), { target: { value: "11" } });
    fireEvent.change(within(allocation).getByLabelText("Gang"), { target: { value: "6" } });
    fireEvent.change(within(allocation).getByLabelText("Work"), { target: { value: "DIRECT_WAGON_TO_TRUCK" } });
    fireEvent.change(within(allocation).getByLabelText("Truck for direct loading"), { target: { value: "7" } });
    fireEvent.change(within(allocation).getByLabelText("Allotted bags"), { target: { value: "60" } });
    fireEvent.click(within(allocation).getByRole("button", { name: "Assign Gang" }));
    fireEvent.click(await screen.findByRole("button", { name: "Record work done" }));
    const completion = screen.getByRole("form", { name: "Record receipt gang work done" });
    expect(within(completion).getByText(/60 bags allotted/)).toBeTruthy();
    fireEvent.change(within(completion).getByLabelText("Actual bags worked"), { target: { value: "50" } });
    fireEvent.click(within(completion).getByRole("button", { name: "Save Work Done" }));
    await screen.findByText("HTX-GANG-WORK");
    const table = screen.getByRole("table", { name: "Gang work allotments" });
    expect(within(table).getByText("50")).toBeTruthy();
    expect(within(table).getByText("COMPLETED")).toBeTruthy();
    expect(screen.queryByRole("form", { name: "Create Receipt Operation" })).toBeNull();
    const completionCall = api.mock.calls.find(([path]) => path.endsWith("/20/receipt-work"));
    expect(JSON.parse(String(completionCall?.[1]?.body))).toMatchObject({ actual_bags: 50, work_date: day, record_physical_movement: false });
    expect(api.mock.calls.some(([path, options]) => options?.method === "POST" && ["/api/v1/operations", "/api/v1/operations/transactions"].includes(path))).toBe(false);
  });

  it("keeps actual work for retry and prevents internal work from adding physical stock", async () => {
    api.mockRejectedValueOnce(new Error("Connection interrupted")).mockResolvedValueOnce({ transaction_code: "HTX-RETRY" });
    const saved = vi.fn().mockResolvedValue(undefined);
    render(<ReceiptGangWorkDone assignment={{ id: 20, wagon_number: "W01", gang_code: "G6", handling_activity: "Pilling",
      activity_code: "PILLING", planned_bags: 60, actual_bags: 0, status: "IN_PROGRESS" }} locked={false} receiptDate="2000-01-01" onSaved={saved} onCancel={vi.fn()} />);
    expect(screen.queryByRole("checkbox")).toBeNull();
    fireEvent.change(screen.getByLabelText("Actual bags worked"), { target: { value: "50" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Work Done" }));
    await screen.findByText("Connection interrupted");
    expect((screen.getByLabelText("Actual bags worked") as HTMLInputElement).value).toBe("50");
    fireEvent.click(screen.getByRole("button", { name: "Save Work Done" }));
    await waitFor(() => expect(saved).toHaveBeenCalledOnce());
    expect(api.mock.calls[0]).toEqual(api.mock.calls[1]);
  });
  it("lets field users open administrator operations without a movement creation form", async () => {
    const normal = api.getMockImplementation()!;
    api.mockImplementation(async (path, options) => path.startsWith("/api/v1/operations?operation_kind=RECEIPT") ? [operation] : normal(path, options));
    render(<OperationsPage kind="RECEIPT" user={user} masters={masters} lang="en" onOfflineQueued={vi.fn()} onRefreshMasters={vi.fn().mockResolvedValue(undefined)} />);
    fireEvent.click(await screen.findByRole("button", { name: /RCP-10/ }));
    await screen.findByText(/Railway Wagons/);
    expect(screen.queryByRole("form", { name: "Create Receipt Operation" })).toBeNull();
    expect(screen.queryByLabelText("Dispatch sheet")).toBeNull();
    expect(api.mock.calls.some(([path, options]) => options?.method === "POST" && ["/api/v1/operations", "/api/v1/operations/receipt-with-dispatch-sheet"].includes(path))).toBe(false);
  });
  it("uploads an FCI dispatch workbook through an existing receipt's wagon importer", async () => {
    const onImported = vi.fn().mockResolvedValue(undefined);
    api.mockImplementation(async (_path, options) => {
      const dryRun = (options?.body as FormData).get("preview") === "true";
      return { ...preview, imported: dryRun ? 0 : 1, source_sheet: "Wagon Statement", source_format: "FCI consolidated wagon statement",
        weight_basis: "Net weight", original_bags: 117, made_up_bags: 3, receipt_totals_updated: !dryRun };
    });
    render(<WagonExcelImport operationId={10} locked={false} onImported={onImported} />);
    const file = new File(["fixture"], "centre-dispatch.xlsx");
    fireEvent.change(screen.getByLabelText("Wagon workbook"), { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: "Preview wagons" }));
    await screen.findByText(/Source: Wagon Statement/);
    expect(screen.getByText("117 original bags + 3 made-up bags.")).toBeTruthy();
    expect(screen.getByText(/00123456789: ready · 120 bags · 6.6667 MT/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Import 1 wagons" }));
    await waitFor(() => expect(onImported).toHaveBeenCalledOnce());
    expect(screen.getByText(/Receipt planned totals updated/)).toBeTruthy();
    expect(api.mock.calls.map(([path]) => path)).toEqual([
      "/api/v1/operations/10/wagons/import-excel", "/api/v1/operations/10/wagons/import-excel",
    ]);
    expect((api.mock.calls[0][1]?.body as FormData).get("file")).toBe(file);
    expect((api.mock.calls[1][1]?.body as FormData).get("preview")).toBe("false");
  });

  it("blocks existing-receipt import when a wagon has conflicting quantities", async () => {
    api.mockResolvedValue({ ready: 1, invalid: 1, imported: 0, rows: [
      { row: 16, status: "invalid", detail: "This wagon already exists with different bags or weight." },
    ] });
    render(<WagonExcelImport operationId={10} locked={false} onImported={vi.fn()} />);
    fireEvent.change(screen.getByLabelText("Wagon workbook"), { target: { files: [new File(["fixture"], "centre.xlsx")] } });
    fireEvent.click(screen.getByRole("button", { name: "Preview wagons" }));
    const button = await screen.findByRole("button", { name: "Import 1 wagons" });
    expect((button as HTMLButtonElement).disabled).toBe(true);
  });

  it("shows the FCI source sheet, net weight basis and made-up bag breakdown", async () => {
    const normal = api.getMockImplementation()!;
    api.mockImplementation(async (path, options) => path === "/api/v1/operations/dispatch-sheet/preview" ? {
      ...preview, total_bags: 2558, total_weight_mt: "125.51810", source_sheet: "Wagon Statement",
      source_format: "FCI consolidated wagon statement", weight_basis: "Net weight", source_weight_unit: "quintals",
      original_bags: 2555, made_up_bags: 3, uses_saved_formula_values: true,
      rows: [{ row: 16, status: "ready", wagon_number: "QA 00101", expected_bags: 1284,
        original_bags: 1281, made_up_bags: 3, expected_weight_mt: "62.75702" }],
    } : normal(path, options));
    receiptPage();
    await upload();
    expect(screen.getByText(/Source: Wagon Statement/).textContent).toContain("Net weight (quintals converted to MT)");
    expect(screen.getByText("2555 original bags + 3 made-up bags.")).toBeTruthy();
    expect(screen.getByText("1281 original + 3 made-up")).toBeTruthy();
    expect(screen.getByText(/Using the workbook’s saved calculated values/)).toBeTruthy();
    expect((screen.getByLabelText("Expected bags") as HTMLInputElement).value).toBe("2558");
  });

  it("previews before creation, submits one multipart request and loads the imported wagon for assignment", async () => {
    receiptPage();
    await upload();
    expect((screen.getByLabelText("Expected bags") as HTMLInputElement).value).toBe("120");
    fireEvent.click(screen.getByRole("button", { name: "Create Receipt with Dispatch Sheet" }));
    const assignment = await screen.findByRole("form", { name: "Assign gang to receipt wagon" });
    expect(within(assignment).getByRole("option", { name: "00123456789 · 120 bags · 6.6667 MT" })).toBeTruthy();
    const requests = api.mock.calls.filter(([path]) => path === "/api/v1/operations/receipt-with-dispatch-sheet");
    expect(requests).toHaveLength(1);
    const body = requests[0][1]?.body as FormData;
    expect((body.get("file") as File).name).toBe("dispatch.xlsx");
    expect(JSON.parse(String(body.get("payload")))).toMatchObject({ expected_bags: 120, planned_wagons: 1, expected_weight_mt: "6.6667" });
    expect(api.mock.calls.some(([path, options]) => path === "/api/v1/operations" && options?.method === "POST")).toBe(false);
  });

  it("blocks invalid rows and removes a selected sheet when switching to road receipt", async () => {
    api.mockImplementation(async (path) => path === "/api/v1/operations/dispatch-sheet/preview"
      ? { ...preview, invalid: 1, rows: [{ row: 2, status: "invalid", detail: "Duplicate wagon" }] } : []);
    receiptPage();
    await upload();
    expect((screen.getByRole("button", { name: "Create Receipt with Dispatch Sheet" }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText("Duplicate wagon")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Operation type"), { target: { value: "ROAD_RECEIPT" } });
    expect(screen.queryByLabelText("Dispatch sheet")).toBeNull();
    expect((screen.getByRole("button", { name: "Create Operation" }) as HTMLButtonElement).disabled).toBe(false);
  });

  it("keeps the request key on a failed creation so retrying cannot duplicate the receipt", async () => {
    const normal = api.getMockImplementation()!;
    let tries = 0;
    api.mockImplementation(async (path, options) => {
      if (path === "/api/v1/operations/receipt-with-dispatch-sheet" && tries++ === 0) throw new Error("Connection lost");
      return normal(path, options);
    });
    receiptPage();
    await upload();
    fireEvent.click(screen.getByRole("button", { name: "Create Receipt with Dispatch Sheet" }));
    await screen.findByText("Connection lost");
    fireEvent.click(screen.getByRole("button", { name: "Create Receipt with Dispatch Sheet" }));
    await screen.findByRole("form", { name: "Assign gang to receipt wagon" });
    const keys = api.mock.calls.filter(([path]) => path === "/api/v1/operations/receipt-with-dispatch-sheet")
      .map(([, options]) => JSON.parse(String((options?.body as FormData).get("payload"))).idempotency_key);
    expect(keys).toHaveLength(2);
    expect(keys[0]).toBeTruthy();
    expect(keys[0]).toBe(keys[1]);
  });

  it("shows wagon bags and MT, fills planned bags, and allows a partial truck and gang assignment", async () => {
    const onAssigned = vi.fn().mockResolvedValue(undefined);
    render(<ReceiptWagonAssignment operation={operation} wagons={[wagon]} activities={masters.activityTypes}
      gangs={[{ id: 6, gang_code: "G6", gang_name: "Receipt gang", contractor_id: 2, assigned_depot_id: 1, availability_status: "AVAILABLE" }]}
      trucks={[{ id: 7, registration_number: "GJ00DS0001", contractor_id: 2, status: "AVAILABLE" }]} onAssigned={onAssigned} />);
    fireEvent.change(screen.getByLabelText("Wagon"), { target: { value: "11" } });
    expect((screen.getByLabelText("Allotted bags") as HTMLInputElement).value).toBe("120");
    fireEvent.change(screen.getByLabelText("Gang"), { target: { value: "6" } });
    fireEvent.change(screen.getByLabelText("Work"), { target: { value: "DIRECT_WAGON_TO_TRUCK" } });
    fireEvent.change(screen.getByLabelText("Truck for direct loading"), { target: { value: "7" } });
    fireEvent.change(screen.getByLabelText("Allotted bags"), { target: { value: "60" } });
    fireEvent.click(screen.getByRole("button", { name: "Assign Gang" }));
    await waitFor(() => expect(onAssigned).toHaveBeenCalledOnce());
    expect(JSON.parse(String(api.mock.calls[0][1]?.body))).toEqual({ wagon_id: 11, gang_id: 6, truck_id: 7, activity_type_id: 5, planned_bags: 60 });
  });
});
