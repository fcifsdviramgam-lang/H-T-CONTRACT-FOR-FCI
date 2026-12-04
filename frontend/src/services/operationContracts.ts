import type { MasterBundle } from "../types";

type Contract = MasterBundle["contracts"][number];

export function selectableOperationContracts(masters: MasterBundle) {
  const depots = new Set(masters.depots.map((d) => d.id));
  const contractors = new Set(masters.contractors.map((c) => c.id));
  return masters.contracts.filter((c) => c.is_active !== false && contractors.has(c.contractor_id)
    && (c.depot_id == null ? depots.size > 0 : depots.has(c.depot_id)));
}

export function operationContractProblem(contract: Contract, depotId: string, contractorId: string, date: string) {
  if (!date || date < contract.commencement_date || date > contract.expiry_date) {
    return `This contract is valid from ${contract.commencement_date} to ${contract.expiry_date}. Enter the actual operation date within that period.`;
  }
  if (!depotId || (contract.depot_id != null && String(contract.depot_id) !== depotId)) {
    return "Select a depot covered by this contract.";
  }
  if (String(contract.contractor_id) !== contractorId) {
    return "Select the contractor named on this contract.";
  }
  return "";
}
