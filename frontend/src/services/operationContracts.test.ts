import { describe, expect, it } from "vitest";
import type { MasterBundle } from "../types";
import { operationContractProblem, selectableOperationContracts } from "./operationContracts";

const contract: MasterBundle["contracts"][number] = {
  id: 1, contract_number: "FCI/WORK-101", contractor_id: 3, contract_type: "HTC", depot_id: 2,
  is_active: true, commencement_date: "2026-01-05", expiry_date: "2026-12-31",
  default_gst_percent: "0", default_tds_percent: "0", rounding_rule: "NEAREST_PAISA",
};

const masters: MasterBundle = {
  depots: [{ id: 2, code: "DEP02", name: "Assigned depot" }], contractors: [{ id: 3, code: "CTR03", name: "Active contractor" }],
  contracts: [contract, { ...contract, id: 2, depot_id: 55 }, { ...contract, id: 3, is_active: false },
    { ...contract, id: 4, depot_id: null }, { ...contract, id: 5, contractor_id: 90 }],
  sidings: [], godowns: [], commodities: [], activityTypes: [],
};

describe("operation contract selection", () => {
  it("lists available contracts before selecting a depot or contractor, without exposing other depot options", () => {
    expect(selectableOperationContracts(masters).map((c) => c.id)).toEqual([1, 4]);
    expect(selectableOperationContracts({ ...masters, depots: [] })).toEqual([]);
  });

  it("keeps contracts discoverable outside their recorded dates but blocks using them", () => {
    expect(selectableOperationContracts(masters)).toContain(contract);
    expect(operationContractProblem(contract, "2", "3", "2026-01-04")).toContain("2026-01-05");
    expect(operationContractProblem(contract, "2", "3", "2027-01-01")).toContain("2026-12-31");
    expect(operationContractProblem(contract, "2", "3", "2026-01-05")).toBe("");
    expect(operationContractProblem(contract, "2", "3", "2026-12-31")).toBe("");
  });

  it("requires the correct contractor and depot before saving", () => {
    expect(operationContractProblem(contract, "55", "3", "2026-06-14")).toContain("depot");
    expect(operationContractProblem(contract, "2", "90", "2026-06-14")).toContain("contractor");
    expect(operationContractProblem({ ...contract, depot_id: null }, "", "3", "2026-06-14")).toContain("depot");
  });
});
