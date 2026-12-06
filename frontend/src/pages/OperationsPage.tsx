import { ReceiptWagonAssignment } from "../components/ReceiptWagonAssignment";
import { ReceiptGangWorkDone, type ReceiptGangWork } from "../components/ReceiptGangWorkDone";
import React, { useEffect, useRef, useState } from "react";
import { Plus, Repeat, CheckCircle2, Activity } from "lucide-react";
import { apiFetch } from "../services/api";
import { operationContractProblem, selectableOperationContracts } from "../services/operationContracts";
import { getLastQuickSelection, saveLastQuickSelection } from "../services/offlineQueue";
import { AuthUser, Language, MasterBundle } from "../types";
import { t } from "../i18n/translations";
import { WagonExcelImport } from "../components/WagonExcelImport";
import { DispatchSheetUpload, type DispatchSheet } from "../components/DispatchSheetUpload";

const detailInput = "block w-full h-10 px-2 rounded-lg border border-slate-300 text-sm bg-white";
const istTime = new Intl.DateTimeFormat("en-IN", {
  timeZone: "Asia/Kolkata", day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit",
});
function displayIst(value: string | null | undefined) {
  if (!value) return "—";
  const timestamp = new Date(/[zZ]|[+-]\d{2}:\d{2}$/.test(value) ? value : value + "Z");
  return Number.isFinite(timestamp.getTime()) ? istTime.format(timestamp) : "—";
}

interface OperationsPageProps {
  kind: "RECEIPT" | "ISSUE";
  user: AuthUser;
  masters: MasterBundle;
  lang: Language;
  onOfflineQueued: () => void;
  onRefreshMasters: () => Promise<void>;
}

export const OperationsPage: React.FC<OperationsPageProps> = ({ kind, user, masters, lang, onOfflineQueued, onRefreshMasters }) => {
  const [ops, setOps] = useState<any[]>([]);
  const [selectedOp, setSelectedOp] = useState<any | null>(null);
  const [wagons, setWagons] = useState<any[]>([]);
  const [txns, setTxns] = useState<any[]>([]);
  const [liveRows, setLiveRows] = useState<any[]>([]);
  const [receiptWork, setReceiptWork] = useState<ReceiptGangWork | null>(null);
  const [gangs, setGangs] = useState<any[]>([]);
  const [trucks, setTrucks] = useState<any[]>([]);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  // Create Operation form
  const [subtype, setSubtype] = useState(kind === "RECEIPT" ? "RAILWAY_RECEIPT" : "RAILWAY_DISPATCH");
  const [depotId, setDepotId] = useState("");
  const [contractorId, setContractorId] = useState("");
  const [contractId, setContractId] = useState("");
  const [operationDate, setOperationDate] = useState(() =>
    new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date()));
  const [mastersLoading, setMastersLoading] = useState(false);
  const [mastersError, setMastersError] = useState("");
  const contractOptions = selectableOperationContracts(masters);
  const selectedContract = contractOptions.find((c) => String(c.id) === contractId);
  const contractProblem = selectedContract
    ? operationContractProblem(selectedContract, depotId, contractorId, operationDate)
    : contractId ? "This contract is no longer available. Select another contract or contact your administrator." : "";

  const refreshContracts = React.useCallback(async () => {
    setMastersLoading(true);
    setMastersError("");
    try {
      await onRefreshMasters();
    } catch {
      setMastersError("Could not refresh Master data. Check your connection and try Refresh master data.");
    } finally {
      setMastersLoading(false);
    }
  }, [onRefreshMasters]);
  useEffect(() => {
    void refreshContracts();
  }, [refreshContracts]);

  const chooseContract = (id: string) => {
    setContractId(id);
    const contract = contractOptions.find((c) => String(c.id) === id);
    if (!contract) return;
    setContractorId(String(contract.contractor_id));
    // Only fill a depot if the selected contract specifies one, or only one is available.
    if (contract.depot_id != null) setDepotId(String(contract.depot_id));
    else if (!depotId && masters.depots.length === 1) setDepotId(String(masters.depots[0].id));
  };

  const [commodityId, setCommodityId] = useState("");
  const [rakeNumber, setRakeNumber] = useState("");
  const [expectedBags, setExpectedBags] = useState("1000");
  const [dispatchSheet, setDispatchSheet] = useState<DispatchSheet | null>(null);
  const [creating, setCreating] = useState(false);
  const createPending = useRef(false);
  const receiptRequestKey = useRef("");

  // Add Wagon form
  const [wagonNo, setWagonNo] = useState("");
  const [wagonExpBags, setWagonExpBags] = useState("1000");

  // Universal Handling Entry (Mobile-first)
  const [txnWagonId, setTxnWagonId] = useState("");
  const [txnTruckId, setTxnTruckId] = useState("");
  const [txnGangId, setTxnGangId] = useState("");
  const [txnActivityId, setTxnActivityId] = useState("");
  const [txnSource, setTxnSource] = useState(kind === "RECEIPT" ? "Wagon" : "Godown");
  const [txnDest, setTxnDest] = useState(kind === "RECEIPT" ? "Truck / Platform" : "Wagon / Truck");
  const [txnBags, setTxnBags] = useState("");
  const [recordPhysical, setRecordPhysical] = useState(false);
  const [movementMode, setMovementMode] = useState("ACTIVITY");
  const [bagLedger, setBagLedger] = useState<any | null>(null);
  const [savingHandling, setSavingHandling] = useState(false);
  const handlingPending = useRef(false);

  // Gang Allocation Workbench (Multi-Wagon / Multi-Truck)
  const [allocGangId, setAllocGangId] = useState("");
  const [allocWagonIds, setAllocWagonIds] = useState<number[]>([]);
  const [allocTruckIds, setAllocTruckIds] = useState<number[]>([]);
  const [allocActivityId, setAllocActivityId] = useState("");
  const [allocPlannedBags, setAllocPlannedBags] = useState("500");

  const loadList = async () => {
    // Operations are the primary content of this page. Keep them visible even
    // when a field user's permissions block an optional gang or truck list.
    const opList = await apiFetch<any[]>(`/api/v1/operations?operation_kind=${kind}`);
    setOps(opList);
    const [gList, tList] = await Promise.all([
      apiFetch<any[]>("/api/v1/labour/gangs").catch(() => []),
      apiFetch<any[]>("/api/v1/trucks").catch(() => []),
    ]);
    setGangs(gList);
    setTrucks(tList);
  };

  const loadSelected = async (opId: number) => {
    if (selectedOp?.id !== opId) {
      setReceiptWork(null);
      setTxnWagonId("");
      setTxnTruckId("");
      setBagLedger(null);
      setMovementMode("ACTIVITY");
    }
    const [detail, wList, txList, live] = await Promise.all([
      apiFetch<any>(`/api/v1/operations/${opId}`),
      apiFetch<any[]>(`/api/v1/operations/${opId}/wagons`),
      apiFetch<any[]>(`/api/v1/operations/${opId}/transactions`),
      apiFetch<any[]>(`/api/v1/operations/${opId}/live-monitor`),
    ]);
    if (selectedOp?.id !== detail.id) setRecordPhysical(false);
    setSelectedOp(detail);
    setWagons(wList);
    setTxns(txList);
    setLiveRows(live);
  };

  useEffect(() => {
    if (kind !== "RECEIPT" || !selectedOp || !txnWagonId) {
      setBagLedger(null);
      return;
    }
    let active = true;
    apiFetch<any>(`/api/v1/operations/wagons/${txnWagonId}/bag-ledger`)
      .then((ledger) => { if (active) setBagLedger(ledger); })
      .catch(() => { if (active) { setBagLedger(null); setMovementMode("ACTIVITY"); } });
    return () => { active = false; };
  }, [kind, selectedOp?.id, txnWagonId, txns.length]);

  useEffect(() => {
    setSelectedOp(null);
    setSubtype(kind === "RECEIPT" ? "RAILWAY_RECEIPT" : "RAILWAY_DISPATCH");
    loadList();
  }, [kind]);

  const handleCreateOp = async (e: React.FormEvent) => {
    e.preventDefault();
    if (user.role !== "ADMIN" || createPending.current) return;
    setErr("");
    if (!selectedContract || contractProblem) {
      setErr(contractProblem || "Select a contract before creating the operation.");
      return;
    }
    const form = e.currentTarget as HTMLFormElement;
    const details = new FormData(form);
    const get = (key: string) => String(details.get(key) ?? "").trim() || undefined;
    const placement = get("placement_datetime");
    if ((get("railway_station") || placement) && !rakeNumber.trim()) {
      setErr("Enter the rake number before adding its station or placement time.");
      return;
    }
    if (dispatchSheet && (!dispatchSheet.preview?.ready || dispatchSheet.preview.invalid)) {
      setErr("Preview the dispatch sheet and correct all invalid rows before creating the receipt.");
      return;
    }
    createPending.current = true;
    setCreating(true);
    try {
      const payload = {
          operation_kind: kind,
          operation_subtype: subtype,
          operation_date: operationDate,
          expiry_date: kind === "RECEIPT" ? get("expiry_date") : undefined,
          depot_id: Number(depotId),
          contractor_id: Number(contractorId),
          contract_id: Number(contractId),
          commodity_id: Number(commodityId),
          rake_number: rakeNumber.trim() || undefined,
          expected_bags: dispatchSheet?.preview?.total_bags ?? Number(expectedBags || 0),
          railway_siding_id: get("railway_siding_id") ? Number(get("railway_siding_id")) : undefined,
          variety: get("variety"),
          crop_year: get("crop_year"),
          consignor: get("consignor"),
          consignee: get("consignee"),
          destination: get("destination"),
          railway_receipt_number: get("railway_receipt_number"),
          movement_order_number: get("movement_order_number"),
          release_order_number: get("release_order_number"),
          railway_station: get("railway_station"),
          placement_datetime: placement ? new Date(placement + "+05:30").toISOString() : undefined,
          planned_wagons: dispatchSheet?.preview?.ready ?? Number(get("planned_wagons") || 0),
          planned_trucks: Number(get("planned_trucks") || 0),
          expected_weight_mt: dispatchSheet?.preview?.total_weight_mt ?? get("expected_weight_mt") ?? "0",
          remarks: get("remarks"),
      };
      let created;
      if (dispatchSheet) {
        receiptRequestKey.current ||= crypto.randomUUID();
        const body = new FormData();
        body.set("payload", JSON.stringify({ ...payload, idempotency_key: receiptRequestKey.current }));
        body.set("file", dispatchSheet.file);
        created = await apiFetch<any>("/api/v1/operations/receipt-with-dispatch-sheet", { method: "POST", body });
      } else {
        created = await apiFetch<any>("/api/v1/operations", { method: "POST", body: JSON.stringify(payload) });
      }
      form.reset();
      setRakeNumber("");
      setDispatchSheet(null);
      receiptRequestKey.current = "";
      setMsg(`Created ${created.operation_number}${dispatchSheet ? ` with ${created.planned_wagons} wagons from the dispatch sheet. Select a wagon below to assign a gang or truck.` : ""}`);
      try {
        await loadList();
        await loadSelected(created.id);
      } catch { setErr("Receipt saved. Reopen it from the operations list to load wagons and assignments."); }
    } catch (e: any) {
      setErr(e.message);
    } finally {
      createPending.current = false;
      setCreating(false);
    }
  };

  const handleAddWagon = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedOp) return;
    setErr("");
    try {
      await apiFetch("/api/v1/operations/wagons", {
        method: "POST",
        body: JSON.stringify({
          operation_id: selectedOp.id,
          wagon_number: wagonNo,
          commodity_id: selectedOp.commodity_id,
          expected_bags: Number(wagonExpBags || 0),
        }),
      });
      setWagonNo("");
      await loadSelected(selectedOp.id);
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const handleQuickHandlingSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedOp || handlingPending.current) return;
    handlingPending.current = true;
    setSavingHandling(true);
    setErr("");
    const movementOptions: Record<string, string[]> = {
      DIRECT: ["WAGON", "TRUCK", "DIRECT_WAGON_TO_TRUCK"],
      PILLING: ["WAGON", "PLATFORM", "WAGON_TO_PLATFORM_PILLING"],
      PLATFORM_TRUCK: ["PLATFORM", "TRUCK", "PLATFORM_TO_TRUCK"],
    };
    const movement = movementMode === "ACTIVITY" ? null : movementOptions[movementMode];
    const activityId = movement
      ? masters.activityTypes.find((a) => a.code === movement[2])?.id
      : Number(txnActivityId);
    if (!activityId || (movement && (!txnWagonId || (movement[1] === "TRUCK" && !txnTruckId)))) {
      setErr("Select a wagon and, for truck transfers, a truck before saving.");
      handlingPending.current = false;
      setSavingHandling(false);
      return;
    }
    const payload = {
      operation_id: selectedOp.id,
      transaction_date: new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Kolkata",
        year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date()),
      source_location: movement?.[0] || txnSource,
      destination_location: movement?.[1] || txnDest,
      movement_source: movement?.[0],
      movement_destination: movement?.[1],
      wagon_id: txnWagonId ? Number(txnWagonId) : undefined,
      truck_id: (movement?.[1] === "PLATFORM" ? undefined : txnTruckId ? Number(txnTruckId) : undefined),
      gang_id: txnGangId ? Number(txnGangId) : undefined,
      activity_type_id: activityId,
      planned_bags: Number(txnBags || 0),
      actual_bags: Number(txnBags || 0),
      record_physical_movement: movement ? false : recordPhysical,
    };
    saveLastQuickSelection({ txnWagonId, txnTruckId, txnGangId, txnActivityId, txnSource, txnDest });
    try {
      const r = await apiFetch<any>("/api/v1/operations/transactions", {
        method: "POST",
        body: JSON.stringify(payload),
        queueOfflineOnFail: true,
        offlineLabel: `${kind} Handling (${txnBags} bags)`,
      });
      setTxnBags("");
      setRecordPhysical(false);
      if (r.queuedOffline) {
        setMsg("Saved offline to queue — will sync when internet returns.");
        onOfflineQueued();
      } else {
        setMsg(`Recorded ${r.transaction_code}`);
        await loadSelected(selectedOp.id);
      }
    } catch (e: any) {
      setErr(e.message);
    } finally {
      handlingPending.current = false;
      setSavingHandling(false);
    }
  };

  const repeatLast = () => {
    const last = getLastQuickSelection();
    if (!last) return;
    setRecordPhysical(false);
    if (last.txnWagonId) setTxnWagonId(String(last.txnWagonId));
    if (last.txnTruckId) setTxnTruckId(String(last.txnTruckId));
    if (last.txnGangId) setTxnGangId(String(last.txnGangId));
    if (last.txnActivityId) setTxnActivityId(String(last.txnActivityId));
    if (last.txnSource) setTxnSource(String(last.txnSource));
    if (last.txnDest) setTxnDest(String(last.txnDest));
  };

  const handleAllocateGang = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedOp) return;
    setErr("");
    try {
      await apiFetch("/api/v1/operations/allocations", {
        method: "POST",
        body: JSON.stringify({
          operation_id: selectedOp.id,
          gang_id: Number(allocGangId),
          wagon_ids: allocWagonIds,
          truck_ids: allocTruckIds,
          activity_type_id: Number(allocActivityId),
          planned_bags: Number(allocPlannedBags || 0),
        }),
      });
      setMsg("Gang allocation saved.");
      await loadSelected(selectedOp.id);
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const completeAssignment = async (row: any) => {
    setErr("");
    const entered = window.prompt("Enter the actual bags handled to complete this assignment:",
      row.actual_bags > 0 ? String(row.actual_bags) : "");
    if (entered === null) return;
    if (!/^\d+$/.test(entered.trim()) || !Number.isSafeInteger(Number(entered)) || Number(entered) > 2147483647) {
      setErr("Enter the actual number of bags as a whole number.");
      return;
    }
    const actual = Number(entered);
    try {
      await apiFetch(`/api/v1/operations/allocations/${row.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: "COMPLETED", actual_bags: actual }),
      });
      setMsg(`Assignment completed and gang ${row.gang_code} updated.`);
      if (selectedOp) await loadSelected(selectedOp.id);
      await loadList();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const authorizeCorrection = async (tx: any) => {
    const newBags = window.prompt(`New actual bags for ${tx.transaction_code} (current: ${tx.actual_bags}):`, String(tx.actual_bags));
    if (!newBags) return;
    const reason = window.prompt("Mandatory reason for authorized correction (min 5 chars):");
    if (!reason) return;
    setErr("");
    try {
      await apiFetch(`/api/v1/operations/transactions/${tx.id}/authorize-correction`, {
        method: "POST",
        body: JSON.stringify({ actual_bags: Number(newBags), reason }),
      });
      setMsg(`Authorized correction recorded on ${tx.transaction_code}.`);
      if (selectedOp) await loadSelected(selectedOp.id);
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const handleWorkflow = async (action: string) => {
    if (!selectedOp) return;
    try {
      await apiFetch(`/api/v1/operations/${selectedOp.id}/workflow`, {
        method: "POST",
        body: JSON.stringify({ action }),
      });
      setMsg(`Operation status updated to ${action}`);
      await loadSelected(selectedOp.id);
      await loadList();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const subtypes =
    kind === "RECEIPT"
      ? ["RAILWAY_RECEIPT", "ROAD_RECEIPT", "DEPOT_TO_DEPOT_RECEIPT", "OTHER_AUTHORIZED_RECEIPT"]
      : ["RAILWAY_DISPATCH", "ROAD_DISPATCH", "DEPOT_TO_DEPOT_TRANSFER", "OTHER_AUTHORIZED_ISSUE"];

  const filteredActivities = masters.activityTypes.filter((a) => a.category === kind || a.category === "BOTH");

  const advancedAllocationForm = (
            <form onSubmit={handleAllocateGang} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
              <select required value={allocGangId} onChange={(e) => setAllocGangId(e.target.value)} className="h-11 px-3 rounded-lg border border-slate-300 text-sm bg-white">
                <option value="">Select Gang</option>
                {gangs.map((g) => <option key={g.id} value={g.id}>{g.gang_code} ({g.availability_status})</option>)}
              </select>
              <select
                multiple
                value={allocWagonIds.map(String)}
                onChange={(e) => setAllocWagonIds(Array.from(e.target.selectedOptions, (o) => Number(o.value)))}
                className="h-20 px-2 py-1 rounded-lg border border-slate-300 text-xs bg-white"
              >
                {wagons.map((w) => <option key={w.id} value={w.id}>Wagon: {w.wagon_number}</option>)}
              </select>
              <select
                multiple
                value={allocTruckIds.map(String)}
                onChange={(e) => setAllocTruckIds(Array.from(e.target.selectedOptions, (o) => Number(o.value)))}
                className="h-20 px-2 py-1 rounded-lg border border-slate-300 text-xs bg-white"
              >
                {trucks.map((tr) => <option key={tr.id} value={tr.id}>Truck: {tr.registration_number}</option>)}
              </select>
              <select required value={allocActivityId} onChange={(e) => setAllocActivityId(e.target.value)} className="h-11 px-3 rounded-lg border border-slate-300 text-sm bg-white">
                <option value="">Select Activity</option>
                {filteredActivities.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
              </select>
              <div className="flex flex-col gap-2">
                <input type="number" inputMode="numeric" min="0" value={allocPlannedBags} onChange={(e) => setAllocPlannedBags(e.target.value)} placeholder="Planned Bags" className="h-10 px-3 rounded-lg border border-slate-300 text-sm" />
                <button type="submit" className="h-10 rounded-lg bg-slate-800 text-white text-xs font-medium">Allocate Gang</button>
              </div>
            </form>
  );

  return (
    <div className="space-y-5">
      <div className="p-3 rounded-xl bg-fci-50 border border-fci-600/20 text-xs text-fci-900 font-medium">
        {t(lang, "physicalNotice")}
      </div>
      {msg && <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-sm text-emerald-800">{msg}</div>}
      {err && <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-sm text-red-700">{err}</div>}

      {/* Create Operation Card */}
      {user.role === "ADMIN" ? <form aria-label={`Create ${kind === "RECEIPT" ? "Receipt" : "Issue"} Operation`} onSubmit={handleCreateOp} className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
        <h2 className="text-sm font-bold text-slate-800 flex items-center gap-2">
          <Plus className="w-4 h-4 text-fci-700" /> Create {kind === "RECEIPT" ? "Receipt" : "Issue"} Operation
        </h2>
        <fieldset disabled={creating} className="space-y-3 disabled:opacity-60">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <select aria-label="Operation type" value={subtype} onChange={(e) => { setSubtype(e.target.value); setDispatchSheet(null); receiptRequestKey.current = ""; }} className="h-11 px-3 rounded-lg border border-slate-300 text-sm bg-white">
            {subtypes.map((s) => <option key={s} value={s}>{s.replace(/_/g, " ")}</option>)}
          </select>
          <label className="text-xs font-medium text-slate-700">Contract
            <select aria-label="Contract" required value={selectedContract ? contractId : ""} onChange={(e) => chooseContract(e.target.value)} className={detailInput}>
              <option value="">Select Contract</option>
              {contractOptions.map((c) => {
                const depot = masters.depots.find((d) => d.id === c.depot_id)?.name;
                const contractor = masters.contractors.find((item) => item.id === c.contractor_id)?.name;
                const outsideDates = operationDate && (operationDate < c.commencement_date || operationDate > c.expiry_date);
                return <option key={c.id} value={c.id}>
                  {`${c.contract_number} · ${contractor}${depot ? " · " + depot : ""}${outsideDates ? " (outside operation date)" : ""}`}
                </option>;
              })}
            </select>
          </label>
          <label className="text-xs font-medium text-slate-700">Depot
            <select required value={depotId} onChange={(e) => setDepotId(e.target.value)} className={detailInput}>
              <option value="">Select Depot</option>
              {masters.depots.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
            </select>
          </label>
          <label className="text-xs font-medium text-slate-700">Contractor
            <select required value={contractorId} onChange={(e) => setContractorId(e.target.value)} className={detailInput}>
              <option value="">Select Contractor</option>
              {masters.contractors.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </label>
          <label className="text-xs font-medium text-slate-700">Operation date (IST)
            <input aria-label="Operation date (IST)" type="date" required value={operationDate}
              onChange={(e) => setOperationDate(e.target.value)} className={detailInput} />
          </label>
          <select aria-label="Commodity" required value={commodityId} onChange={(e) => setCommodityId(e.target.value)} className="h-11 px-3 rounded-lg border border-slate-300 text-sm bg-white">
            <option value="">Select Commodity</option>
            {masters.commodities.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
          {kind === "RECEIPT" && <label className="text-xs font-medium text-slate-700">Expiry date (optional)
            <input name="expiry_date" aria-label="Expiry date (optional)" type="date" min={operationDate} className={detailInput} />
            <span className="block mt-1 text-slate-500">Work can continue after this date.</span>
          </label>}
          <input value={rakeNumber} onChange={(e) => setRakeNumber(e.target.value)} placeholder="Rake No (optional)" className="h-11 px-3 rounded-lg border border-slate-300 text-sm" />
          <input aria-label="Expected bags" type="number" inputMode="numeric" min="0" readOnly={!!dispatchSheet} value={dispatchSheet?.preview?.total_bags ?? expectedBags} onChange={(e) => setExpectedBags(e.target.value)} placeholder="Expected Bags" className="h-11 px-3 rounded-lg border border-slate-300 text-sm" />
          <button type="submit" disabled={creating || (!!dispatchSheet && (!dispatchSheet.preview?.ready || !!dispatchSheet.preview.invalid))} className="touch-btn bg-fci-700 hover:bg-fci-800 text-white text-sm disabled:opacity-50">{creating ? "Creating…" : dispatchSheet ? "Create Receipt with Dispatch Sheet" : "Create Operation"}</button>
          <div className="sm:col-span-2 lg:col-span-4 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
            <button type="button" disabled={mastersLoading} onClick={refreshContracts} className="min-h-10 font-semibold text-fci-700 underline disabled:opacity-60">
              {mastersLoading ? "Refreshing master data…" : "Refresh master data"}
            </button>
            {mastersError && <p role="alert" className="text-red-700">{mastersError}</p>}
            {contractProblem ? <p role="status" className="text-amber-800">{contractProblem}</p>
              : !mastersLoading && !mastersError && !contractOptions.length ? (
                <p role="status" className="text-amber-800">{user.role === "ADMIN"
                  ? "No contracts with an active contractor and depot. Check Settings & Masters."
                  : "No active contracts are available for your assigned depots. Ask your administrator."}</p>
              ) : !contractId && <p className="text-slate-600">Choose a contract to fill its contractor and depot.</p>}
          </div>
        </div>
        {kind === "RECEIPT" && subtype === "RAILWAY_RECEIPT" && <DispatchSheetUpload value={dispatchSheet} disabled={creating}
          onChange={(sheet) => { setDispatchSheet(sheet); receiptRequestKey.current = ""; }} />}
        <details className="border-t border-slate-200 pt-3">
          <summary className="cursor-pointer text-sm font-semibold">Additional operation and railway details</summary>
          <div key={`${kind}-${depotId}`} className="mt-3 grid gap-3 grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 text-xs font-medium">
            <label>Railway siding<select className={detailInput} name="railway_siding_id" defaultValue="">
              <option value="">Select if applicable</option>
              {masters.sidings.filter((s) => String(s.depot_id) === depotId)
                .map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
              {!depotId ? <p className="mt-1 text-slate-600">Select a depot to see its railway sidings.</p>
                : !masters.sidings.some((s) => String(s.depot_id) === depotId) && <p className="mt-1 text-amber-800">
                  {user.role === "ADMIN" ? "No railway sidings linked to this depot. Add or link one in Settings & Masters."
                    : "No railway sidings linked to this depot. Ask your administrator to link one in Masters."}
                </p>}
            </label>
            <label>Commodity variety<input className={detailInput} name="variety" maxLength={80} /></label>
            <label>Crop year<input className={detailInput} name="crop_year" maxLength={20} placeholder="Example: 2026–27" /></label>
            <label>Expected weight (MT){dispatchSheet ? <output className="block p-2">{dispatchSheet.preview?.total_weight_mt ?? "Preview dispatch sheet"}</output>
              : <input className={detailInput} name="expected_weight_mt" type="number" inputMode="decimal" min="0" max="9999999999.9999" step="0.00001" />}</label>
            {kind === "RECEIPT" ? <>
              <label>Consignor<input className={detailInput} name="consignor" maxLength={150} /></label>
              <label>Consignee<input className={detailInput} name="consignee" maxLength={150} /></label>
              <label>Railway receipt number<input className={detailInput} name="railway_receipt_number" maxLength={80} /></label>
            </> : <>
              <label>Movement order number<input className={detailInput} name="movement_order_number" maxLength={80} /></label>
              <label>Release order number<input className={detailInput} name="release_order_number" maxLength={80} /></label>
              <label>Destination<input className={detailInput} name="destination" maxLength={150} /></label>
              <label>Planned trucks<input className={detailInput} name="planned_trucks" type="number" inputMode="numeric" min="0" max="2147483647" step="1" /></label>
            </>}
            <label>Planned wagons{dispatchSheet ? <output className="block p-2">{dispatchSheet.preview?.ready ?? "Preview dispatch sheet"}</output>
              : <input className={detailInput} name="planned_wagons" type="number" inputMode="numeric" min="0" max="2147483647" step="1" />}</label>
            <label>Railway station (with rake)<input className={detailInput} name="railway_station" maxLength={150} /></label>
            <label>Wagon placement (IST, with rake)<input className={detailInput} name="placement_datetime" type="datetime-local" /></label>
            <label>Remarks<textarea className={detailInput} name="remarks" maxLength={2500} /></label>
          </div>
        </details>
        </fieldset>
      </form> : <p className="rounded-xl border border-slate-200 bg-white p-4 text-sm text-slate-700">
        Select an operation created by your administrator to assign gangs and trucks and record completed work.
      </p>}

      {/* Active Operations List */}
      <div className="bg-white rounded-xl border border-slate-200 p-4">
        <h3 className="text-sm font-bold text-slate-800 mb-3">Existing {kind} Operations</h3>
        {!ops.length && <p className="text-sm text-slate-500">{user.role === "ADMIN" ? "No operations yet. Create one above." : "No administrator-created operations are available for your assigned depots. Contact your administrator."}</p>}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
          {ops.map((o) => (
            <button
              key={o.id}
              disabled={receiptWork !== null}
              onClick={() => loadSelected(o.id)}
              className={`text-left p-3 rounded-xl border transition ${
                selectedOp?.id === o.id ? "border-fci-600 bg-fci-50" : "border-slate-200 hover:bg-slate-50"
              }`}
            >
              <div className="flex justify-between items-center">
                <span className="font-bold text-sm text-slate-900">{o.operation_number}</span>
                <span className="text-[11px] px-2 py-0.5 rounded-full bg-slate-200 font-semibold">{o.status}</span>
              </div>
              <div className="text-xs text-slate-600 mt-1">{o.depot_name} • {o.commodity_name}</div>
              {o.expiry_date && <div className="text-xs text-slate-600 mt-1">Expiry: {o.expiry_date}</div>}
              <div className="text-xs text-slate-700 mt-1">
                Physical: <b>{o.actual_physical_bags}</b> / {o.expected_bags} bags
              </div>
            </button>
          ))}
        </div>
      </div>

      {/* Selected Operation Workspace */}
      {selectedOp && (
        <div className="space-y-4">
          <div className="bg-white rounded-xl border border-slate-200 p-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="text-base font-bold text-slate-900">{selectedOp.operation_number} ({selectedOp.status})</h3>
              <p className="text-xs text-slate-600">
                Physical Bags: <b>{selectedOp.reconciliation?.physical_bags ?? 0}</b> | Total Handling Volume: <b>{selectedOp.reconciliation?.total_handling_activity_volume_bags ?? 0}</b> bag-handlings
              </p>
              <details className="mt-2 text-xs text-slate-700">
                <summary className="cursor-pointer font-medium">View operation details</summary>
                <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1">
                  {[
                    ["Date", selectedOp.operation_date], ["Contract", selectedOp.contract_number],
                    ["Expiry date", selectedOp.expiry_date],
                    ["Siding", selectedOp.siding_name], ["Variety", selectedOp.variety], ["Crop year", selectedOp.crop_year],
                    ["Consignor", selectedOp.consignor], ["Consignee", selectedOp.consignee],
                    ["Railway receipt", selectedOp.railway_receipt_number], ["Movement order", selectedOp.movement_order_number],
                    ["Release order", selectedOp.release_order_number], ["Destination", selectedOp.destination],
                    ["Planned wagons", selectedOp.planned_wagons], ["Planned trucks", selectedOp.planned_trucks],
                    ["Expected weight (MT)", selectedOp.expected_weight_mt], ["Remarks", selectedOp.remarks],
                  ].filter(([, value]) => value !== null && value !== undefined && value !== "").map(([label, value]) =>
                    <div key={label}><dt className="font-medium">{label}</dt><dd className="break-words">{value}</dd></div>)}
                  {selectedOp.rakes?.map((rake: any) => <div className="col-span-2" key={rake.id}>
                    <dt className="font-medium">Rake {rake.rake_number}</dt>
                    <dd>{rake.railway_station || "—"} · Placement (IST): {displayIst(rake.placement_datetime)}</dd>
                  </div>)}
                </dl>
              </details>
            </div>
            <div className="flex flex-wrap gap-2">
              <button onClick={() => handleWorkflow("SUBMITTED")} className="touch-btn bg-sky-600 text-white text-xs">Submit to Admin</button>
              {user.role === "ADMIN" && (
                <>
                  <button onClick={() => handleWorkflow("APPROVED")} className="touch-btn bg-emerald-700 text-white text-xs flex items-center gap-1">
                    <CheckCircle2 className="w-4 h-4" /> Verify &amp; Approve
                  </button>
                  <button onClick={() => handleWorkflow("RETURNED")} className="touch-btn bg-amber-600 text-white text-xs">Return for Correction</button>
                </>
              )}
            </div>
          </div>

          {/* Wagons + Excel Import */}
          <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h4 className="text-sm font-bold text-slate-800">Railway Wagons ({wagons.length})</h4>
            </div>
            <WagonExcelImport key={selectedOp.id} operationId={selectedOp.id} locked={selectedOp.is_locked}
              onImported={async () => { await loadList(); await loadSelected(selectedOp.id); }} />
            <form onSubmit={handleAddWagon} className="flex flex-wrap gap-2">
              <input required value={wagonNo} onChange={(e) => setWagonNo(e.target.value)} placeholder="Wagon No (e.g. W001)" className="h-10 px-3 rounded-lg border border-slate-300 text-sm" />
              <input type="number" inputMode="numeric" min="0" value={wagonExpBags} onChange={(e) => setWagonExpBags(e.target.value)} placeholder="Expected Bags" className="h-10 px-3 rounded-lg border border-slate-300 text-sm w-36" />
              <button type="submit" className="h-10 px-4 rounded-lg bg-slate-800 text-white text-sm font-medium">Add Wagon</button>
            </form>
            <div className="overflow-x-auto">
              <table className="w-full text-xs border-collapse">
                <thead>
                  <tr className="bg-slate-100 text-left">
                    <th className="p-2 border">Wagon</th>
                    <th className="p-2 border">Expected</th>
                    <th className="p-2 border">Expected weight (MT)</th>
                    <th className="p-2 border">Actual</th>
                    <th className="p-2 border">Balance</th>
                    <th className="p-2 border">Short/Excess</th>
                    <th className="p-2 border">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {wagons.map((w) => (
                    <tr key={w.id} className="border-b">
                      <td className="p-2 border font-semibold">{w.wagon_number}</td>
                      <td className="p-2 border">{w.expected_bags}</td>
                      <td className="p-2 border">{w.expected_weight_mt}</td>
                      <td className="p-2 border">{w.actual_bags}</td>
                      <td className="p-2 border">{w.balance_bags}</td>
                      <td className="p-2 border">{w.shortage_bags > 0 ? `-${w.shortage_bags}` : w.excess_bags > 0 ? `+${w.excess_bags}` : "0"}</td>
                      <td className="p-2 border">{w.status}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Gang-to-Wagon/Truck Multi-Allocation Workbench & Live Monitor */}
          <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
            <h4 className="text-sm font-bold text-slate-800 flex items-center gap-2">
              <Activity className="w-4 h-4 text-fci-700" /> {kind === "RECEIPT" ? "Wagon, Gang Allotment and Work Done" : "Gang-to-Wagon & Truck Allocation + Live Monitor"}
            </h4>
            <ReceiptWagonAssignment key={`${kind}-${selectedOp.id}`} kind={kind} operation={selectedOp} wagons={wagons} gangs={gangs}
              trucks={trucks} activities={filteredActivities} onAssigned={() => loadSelected(selectedOp.id)} />
            {kind === "RECEIPT" && <p className="text-sm text-slate-600">Select a wagon, gang, work activity and allotted bags. After the gang finishes, choose Record work done for that allotment below.</p>}
            {receiptWork && <ReceiptGangWorkDone key={`${selectedOp.id}-${receiptWork.id}`} assignment={receiptWork} locked={selectedOp.is_locked}
              receiptDate={selectedOp.operation_date} onCancel={() => setReceiptWork(null)} onSaved={async () => {
                await loadSelected(selectedOp.id); await loadList(); setReceiptWork(null); setMsg("Gang work recorded and allotment completed. Actual work is ready for administrator verification.");
              }} />}
            <details className="border-t border-slate-200 pt-2">
              <summary className="cursor-pointer text-sm font-medium text-slate-700">Advanced multi-wagon or multi-truck allocation</summary>
              <div className="pt-3">{advancedAllocationForm}</div>
            </details>

            {liveRows.length > 0 && (
              <div className="overflow-x-auto">
                <table aria-label="Gang work allotments" className="w-full text-xs border-collapse">
                  <thead>
                    <tr className="bg-slate-100 text-left">
                      <th className="p-2 border">Wagon</th>
                      <th className="p-2 border">Truck</th>
                      <th className="p-2 border">Gang</th>
                      <th className="p-2 border">Labour</th>
                      <th className="p-2 border">Activity</th>
                      <th className="p-2 border">Allotted bags</th>
                      <th className="p-2 border">Work done bags</th>
                      <th className="p-2 border">Balance</th>
                      <th className="p-2 border">Started (IST)</th>
                      <th className="p-2 border">Completed (IST)</th>
                      <th className="p-2 border">Status</th>
                      <th className="p-2 border">Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {liveRows.map((r) => (
                      <tr key={r.id}>
                        <td className="p-2 border">{r.wagon_number}</td>
                        <td className="p-2 border">{r.truck_number}</td>
                        <td className="p-2 border font-semibold">{r.gang_code}</td>
                        <td className="p-2 border">{r.labour_count}</td>
                        <td className="p-2 border">{r.handling_activity}</td>
                        <td className="p-2 border">{r.planned_bags}</td>
                        <td className="p-2 border">{r.actual_bags}</td>
                        <td className="p-2 border">{r.balance_bags}</td>
                        <td className="p-2 border">{displayIst(r.start_time)}</td>
                        <td className="p-2 border">{displayIst(r.completion_time)}</td>
                        <td className="p-2 border">
                          <span className={`px-2 py-0.5 rounded-full font-semibold ${
                            r.status === "COMPLETED" ? "bg-emerald-100 text-emerald-800" : r.status === "IN_PROGRESS" ? "bg-amber-100 text-amber-800" : "bg-slate-200 text-slate-700"
                          }`}>{r.status}</span>
                        </td>
                        <td className="p-2 border">
                          {!selectedOp.is_locked && (r.status === "ASSIGNED" || r.status === "IN_PROGRESS") && (
                            <button onClick={() => kind === "RECEIPT" && r.wagon_number !== "-" ? setReceiptWork(r) : void completeAssignment(r)} className="px-2 py-1 rounded bg-emerald-700 text-white font-medium">{kind === "RECEIPT" && r.wagon_number !== "-" ? "Record work done" : "Complete"}</button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {/* Mobile-First Universal Handling Activity Entry */}
          <form onSubmit={handleQuickHandlingSubmit} className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h4 className="text-sm font-bold text-slate-800">Universal Handling Activity Entry</h4>
              <button type="button" onClick={repeatLast} className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-xs font-medium">
                <Repeat className="w-3.5 h-3.5" /> {t(lang, "repeatLast")}
              </button>
            </div>
            {kind === "RECEIPT" && bagLedger && (
              <div className="space-y-2">
                <label className="block text-xs font-medium text-slate-700" htmlFor="bagMovementMode">Bag movement</label>
                <select id="bagMovementMode" value={movementMode} onChange={(e) => { setMovementMode(e.target.value); setRecordPhysical(false); }} className={detailInput}>
                  <option value="ACTIVITY">Activity only / legacy entry</option>
                  <option value="DIRECT">Wagon → Truck (direct)</option>
                  <option value="PILLING">Wagon → Platform</option>
                  <option value="PLATFORM_TRUCK">Platform → Truck</option>
                </select>
                {movementMode !== "ACTIVITY" && <p className="text-xs text-slate-600">Choose a wagon below. Each transfer records handling and updates the bag ledger once. The wagon opening is its planned bag count.</p>}
                {bagLedger && <p className="text-xs text-slate-700">Wagon moved: <strong>{bagLedger.unique_bags_moved_from_wagon}</strong> / {bagLedger.planned_wagon_bags} planned · Planned wagon remainder: <strong>{bagLedger.planned_wagon_balance_bags}</strong> · Platform balance: <strong>{bagLedger.platform_balance_bags}</strong> · Truck received: <strong>{bagLedger.truck_received_bags}</strong></p>}
              </div>
            )}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              <select required={movementMode === "ACTIVITY"} disabled={movementMode !== "ACTIVITY"} value={movementMode === "ACTIVITY" ? txnActivityId : (masters.activityTypes.find((a) => a.code === ({ DIRECT: "DIRECT_WAGON_TO_TRUCK", PILLING: "WAGON_TO_PLATFORM_PILLING", PLATFORM_TRUCK: "PLATFORM_TO_TRUCK" } as Record<string, string>)[movementMode])?.id ?? "")} onChange={(e) => { setTxnActivityId(e.target.value); setRecordPhysical(false); }} className="h-11 px-3 rounded-lg border border-slate-300 text-sm bg-white">
                <option value="">Select Handling Activity</option>
                {filteredActivities.map((a) => <option key={a.id} value={a.id}>{lang === "hi" && a.name_hi ? a.name_hi : a.name}</option>)}
              </select>
              <select value={txnWagonId} onChange={(e) => { setTxnWagonId(e.target.value); setMovementMode("ACTIVITY"); setBagLedger(null); }} className="h-11 px-3 rounded-lg border border-slate-300 text-sm bg-white">
                <option value="">Wagon (optional)</option>
                {wagons.map((w) => <option key={w.id} value={w.id}>{w.wagon_number}</option>)}
              </select>
              <select value={txnTruckId} onChange={(e) => setTxnTruckId(e.target.value)} className="h-11 px-3 rounded-lg border border-slate-300 text-sm bg-white">
                <option value="">Truck (optional)</option>
                {trucks.map((tr) => <option key={tr.id} value={tr.id}>{tr.registration_number}</option>)}
              </select>
              <select value={txnGangId} onChange={(e) => setTxnGangId(e.target.value)} className="h-11 px-3 rounded-lg border border-slate-300 text-sm bg-white">
                <option value="">Labour Gang (optional)</option>
                {gangs.map((g) => <option key={g.id} value={g.id}>{g.gang_code} — {g.gang_name}</option>)}
              </select>
              {movementMode === "ACTIVITY" && <input value={txnSource} onChange={(e) => setTxnSource(e.target.value)} placeholder="Source Location" className="h-11 px-3 rounded-lg border border-slate-300 text-sm" />}
              {movementMode === "ACTIVITY" && <input value={txnDest} onChange={(e) => setTxnDest(e.target.value)} placeholder="Destination Location" className="h-11 px-3 rounded-lg border border-slate-300 text-sm" />}
              <input required type="number" inputMode="numeric" min="0" value={txnBags} onChange={(e) => setTxnBags(e.target.value)} placeholder="Actual Bags Handled" className="h-11 px-3 rounded-lg border border-slate-300 text-sm font-bold" />
              {movementMode === "ACTIVITY" && <label className="flex items-center gap-2 text-xs font-medium text-slate-700 px-2">
                <input type="checkbox" checked={recordPhysical} onChange={(e) => setRecordPhysical(e.target.checked)} className="w-4 h-4" />
                Record one physical stock movement (only if these bags have not already been counted)
              </label>}
            </div>
            <button type="submit" disabled={savingHandling || selectedOp.is_locked} className="touch-btn bg-fci-700 hover:bg-fci-800 text-white text-sm disabled:opacity-50">{savingHandling ? "Saving…" : `${t(lang, "quickSave")} Activity`}</button>
          </form>

          {/* Recorded Transactions */}
          <div className="bg-white rounded-xl border border-slate-200 p-4">
            <h4 className="text-sm font-bold text-slate-800 mb-2">Handling Transactions ({txns.length})</h4>
            <div className="overflow-x-auto">
              <table className="w-full text-xs border-collapse">
                <thead>
                  <tr className="bg-slate-100 text-left">
                    <th className="p-2 border">Code</th>
                    <th className="p-2 border">Activity</th>
                    <th className="p-2 border">Wagon</th>
                    <th className="p-2 border">Truck</th>
                    <th className="p-2 border">Gang</th>
                    <th className="p-2 border">Bags</th>
                    <th className="p-2 border">Physical?</th>
                    <th className="p-2 border">Status</th>
                    {user.role === "ADMIN" && <th className="p-2 border">Admin Action</th>}
                  </tr>
                </thead>
                <tbody>
                  {txns.map((tx) => (
                    <tr key={tx.id}>
                      <td className="p-2 border font-mono">{tx.transaction_code}</td>
                      <td className="p-2 border">{tx.activity_name}</td>
                      <td className="p-2 border">{tx.wagon_number || "-"}</td>
                      <td className="p-2 border">{tx.truck_number || "-"}</td>
                      <td className="p-2 border">{tx.gang_code || "-"}</td>
                      <td className="p-2 border font-semibold">{tx.actual_bags}</td>
                      <td className="p-2 border">{tx.is_physical_stock_event ? "Yes" : "No (Activity Only)"}</td>
                      <td className="p-2 border">{tx.approval_status}</td>
                      {user.role === "ADMIN" && (
                        <td className="p-2 border">
                          <button onClick={() => authorizeCorrection(tx)} className="px-2 py-1 rounded bg-amber-600 text-white">Revise</button>
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
