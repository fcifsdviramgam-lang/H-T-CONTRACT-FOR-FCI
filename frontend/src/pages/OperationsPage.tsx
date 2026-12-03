import { localDate } from "../services/format";
import { SafeForm } from "../components/SafeForm";
import { useEntryDraft } from "../services/useEntryDraft";
import React, { useEffect, useState, useRef } from "react";
import { Plus, Repeat, CheckCircle2, Upload, Activity } from "lucide-react";
import { apiFetch } from "../services/api";
import { getLastQuickSelection, saveLastQuickSelection } from "../services/offlineQueue";
import { AuthUser, Language, MasterBundle } from "../types";
import { t } from "../i18n/translations";

interface OperationsPageProps {
  kind: "RECEIPT" | "ISSUE";
  user: AuthUser;
  masters: MasterBundle;
  lang: Language;
  onOfflineQueued: () => void;
}

export const OperationsPage: React.FC<OperationsPageProps> = ({ kind, user, masters, lang, onOfflineQueued }) => {
  const draftKey = `fci_ht_entry:${user.id}:${kind}:`;
  const [savedOperation, setSavedOperation] = useEntryDraft(draftKey + "operation", "");
  const selectedId = useRef(savedOperation);
  const selectionRequest = useRef<AbortController | null>(null);
  const listRequest = useRef<AbortController | null>(null);
  const [operationPage, setOperationPage] = useState(0);
  const [ops, setOps] = useState<any[]>([]);
  const [selectedOp, setSelectedOp] = useState<any | null>(null);
  const [wagons, setWagons] = useState<any[]>([]);
  const [txns, setTxns] = useState<any[]>([]);
  const [liveRows, setLiveRows] = useState<any[]>([]);
  const [gangs, setGangs] = useState<any[]>([]);
  const [trucks, setTrucks] = useState<any[]>([]);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  // Create Operation form
  const [subtype, setSubtype] = useEntryDraft(draftKey + "subtype", kind === "RECEIPT" ? "RAILWAY_RECEIPT" : "RAILWAY_DISPATCH");
  const [depotId, setDepotId] = useEntryDraft(draftKey + "depot", "");
  const [contractorId, setContractorId] = useEntryDraft(draftKey + "contractor", "");
  const [contractId, setContractId] = useEntryDraft(draftKey + "contract", "");
  const [commodityId, setCommodityId] = useEntryDraft(draftKey + "commodity", "");
  const [rakeNumber, setRakeNumber] = useEntryDraft(draftKey + "rake", "");
  const [expectedBags, setExpectedBags] = useEntryDraft(draftKey + "expected", "1000");

  // Add Wagon form
  const [wagonNo, setWagonNo] = useState("");
  const [wagonExpBags, setWagonExpBags] = useState("1000");

  // Universal Handling Entry (Mobile-first)
  const [txnWagonId, setTxnWagonId] = useEntryDraft(draftKey + "wagon", "");
  const [txnTruckId, setTxnTruckId] = useEntryDraft(draftKey + "truck", "");
  const [txnGangId, setTxnGangId] = useEntryDraft(draftKey + "gang", "");
  const [txnActivityId, setTxnActivityId] = useEntryDraft(draftKey + "activity", "");
  const [txnSource, setTxnSource] = useEntryDraft(draftKey + "source", kind === "RECEIPT" ? "Wagon" : "Godown");
  const [txnDest, setTxnDest] = useEntryDraft(draftKey + "destination", kind === "RECEIPT" ? "Truck / Platform" : "Wagon / Truck");
  const [txnBags, setTxnBags] = useEntryDraft(draftKey + "bags", "");
  const [recordPhysical, setRecordPhysical] = useEntryDraft(draftKey + "physical", true);

  // Gang Allocation Workbench (Multi-Wagon / Multi-Truck)
  const [allocGangId, setAllocGangId] = useState("");
  const [allocWagonIds, setAllocWagonIds] = useState<number[]>([]);
  const [allocTruckIds, setAllocTruckIds] = useState<number[]>([]);
  const [allocActivityId, setAllocActivityId] = useState("");
  const [allocPlannedBags, setAllocPlannedBags] = useState("500");

  const loadList = async () => {
    listRequest.current?.abort();
    const request = new AbortController();
    listRequest.current = request;
    try {
    const [opList, gList, tList] = await Promise.all([
      apiFetch<any[]>(`/api/v1/operations?operation_kind=${kind}&limit=200&offset=${operationPage * 200}`, { signal: request.signal }),
      apiFetch<any[]>("/api/v1/labour/gangs", { signal: request.signal }),
      apiFetch<any[]>("/api/v1/trucks", { signal: request.signal }),
    ]);
    if (request.signal.aborted) return;
    setOps(opList);
    setGangs(gList);
    setTrucks(tList);
    } catch (cause: any) { if (!request.signal.aborted) setErr(cause.message); }
  };

  const loadSelected = async (opId: number) => {
    selectionRequest.current?.abort();
    const request = new AbortController();
    selectionRequest.current = request;
    try {
    const [detail, wList, txList, live] = await Promise.all([
      apiFetch<any>(`/api/v1/operations/${opId}`, { signal: request.signal }),
      apiFetch<any[]>(`/api/v1/operations/${opId}/wagons`, { signal: request.signal }),
      apiFetch<any[]>(`/api/v1/operations/${opId}/transactions`, { signal: request.signal }),
      apiFetch<any[]>(`/api/v1/operations/${opId}/live-monitor`, { signal: request.signal }),
    ]);
    if (request.signal.aborted) return;
    if (selectedId.current !== String(opId)) {
      setTxnWagonId("");
      setAllocWagonIds([]);
      setAllocTruckIds([]);
    }
    selectedId.current = String(opId);
    setSavedOperation(String(opId));
    setSelectedOp(detail);
    setWagons(wList);
    setTxns(txList);
    setLiveRows(live);
    } catch (cause: any) { if (!request.signal.aborted) setErr(cause.message); }
  };

  useEffect(() => {
    setSelectedOp(null);
    loadList().catch((cause) => setErr(cause.message));
    return () => { selectionRequest.current?.abort(); listRequest.current?.abort(); };
  }, [kind, operationPage]);

  useEffect(() => {
    if (savedOperation) void loadSelected(Number(savedOperation));
  }, []);

  const handleCreateOp = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr("");
    try {
      const created = await apiFetch<any>("/api/v1/operations", {
        method: "POST",
        body: JSON.stringify({
          operation_kind: kind,
          operation_subtype: subtype,
          operation_date: localDate(),
          depot_id: Number(depotId),
          contractor_id: Number(contractorId),
          contract_id: Number(contractId),
          commodity_id: Number(commodityId),
          rake_number: rakeNumber || undefined,
          expected_bags: Number(expectedBags || 0),
        }),
      });
      setMsg(`Created ${created.operation_number}`);
      await loadList();
      await loadSelected(created.id);
    } catch (e: any) {
      setErr(e.message);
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

  const handleExcelUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    if (!selectedOp || !e.target.files?.[0]) return;
    const fd = new FormData();
    fd.append("file", e.target.files[0]);
    try {
      const r = await apiFetch<any>(`/api/v1/operations/${selectedOp.id}/wagons/import-excel`, { method: "POST", body: fd });
      setMsg(`Imported ${r.imported} wagons.`);
      await loadSelected(selectedOp.id);
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const handleQuickHandlingSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedOp) return;
    setErr("");
    const payload = {
      operation_id: selectedOp.id,
      transaction_date: localDate(),
      source_location: txnSource,
      destination_location: txnDest,
      wagon_id: txnWagonId ? Number(txnWagonId) : undefined,
      truck_id: txnTruckId ? Number(txnTruckId) : undefined,
      gang_id: txnGangId ? Number(txnGangId) : undefined,
      activity_type_id: Number(txnActivityId),
      planned_bags: Number(txnBags || 0),
      actual_bags: Number(txnBags || 0),
      record_physical_movement: recordPhysical,
    };
    saveLastQuickSelection({ txnWagonId, txnTruckId, txnGangId, txnActivityId, txnSource, txnDest });
    try {
      const r = await apiFetch<any>("/api/v1/operations/transactions", {
        method: "POST",
        body: JSON.stringify(payload),
        queueOfflineOnFail: true,
        offlineLabel: `${kind} Handling (${txnBags} bags)`,
      });
      if (r.queuedOffline) {
        setTxnBags("");
        setMsg("Saved offline to queue — will sync when internet returns.");
        onOfflineQueued();
      } else {
        setMsg(`Recorded ${r.transaction_code}`);
        setTxnBags("");
        await loadSelected(selectedOp.id);
      }
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const repeatLast = () => {
    const last = getLastQuickSelection();
    if (!last) return;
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
    const answer = window.prompt(`Actual bags completed by ${row.gang_code}:`, String(row.actual_bags || 0));
    if (answer === null) return;
    const actual = Number(answer);
    if (!answer.trim() || !Number.isInteger(actual) || actual < 0) { setErr("Enter a whole, non-negative actual bag count."); return; }
    setErr("");
    try {
      await apiFetch(`/api/v1/operations/allocations/${row.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: "COMPLETED", actual_bags: actual, expected_updated_at: row.updated_at }),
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
        body: JSON.stringify({ actual_bags: Number(newBags),
          expected_version: tx.version, reason }),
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

  return (
    <div className="space-y-5">
      <div className="p-3 rounded-xl bg-fci-50 border border-fci-600/20 text-xs text-fci-900 font-medium">
        {t(lang, "physicalNotice")}
      </div>
      {msg && <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-sm text-emerald-800">{msg}</div>}
      {err && <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-sm text-red-700">{err}</div>}

      {/* Create Operation Card */}
      <SafeForm onSubmit={handleCreateOp} className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
        <h2 className="text-sm font-bold text-slate-800 flex items-center gap-2">
          <Plus className="w-4 h-4 text-fci-700" /> Create {kind === "RECEIPT" ? "Receipt" : "Issue"} Operation
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <select value={subtype} onChange={(e) => setSubtype(e.target.value)} className="h-11 px-3 rounded-lg border border-slate-300 text-sm bg-white">
            {subtypes.map((s) => <option key={s} value={s}>{s.replace(/_/g, " ")}</option>)}
          </select>
          <select required value={depotId} onChange={(e) => setDepotId(e.target.value)} className="h-11 px-3 rounded-lg border border-slate-300 text-sm bg-white">
            <option value="">Select Depot</option>
            {masters.depots.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select>
          <select required value={contractorId} onChange={(e) => setContractorId(e.target.value)} className="h-11 px-3 rounded-lg border border-slate-300 text-sm bg-white">
            <option value="">Select Contractor</option>
            {masters.contractors.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
          <select required value={contractId} onChange={(e) => setContractId(e.target.value)} className="h-11 px-3 rounded-lg border border-slate-300 text-sm bg-white">
            <option value="">Select Contract</option>
            {masters.contracts.map((c) => <option key={c.id} value={c.id}>{c.contract_number}</option>)}
          </select>
          <select required value={commodityId} onChange={(e) => setCommodityId(e.target.value)} className="h-11 px-3 rounded-lg border border-slate-300 text-sm bg-white">
            <option value="">Select Commodity</option>
            {masters.commodities.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
          <input value={rakeNumber} onChange={(e) => setRakeNumber(e.target.value)} placeholder="Rake No (optional)" className="h-11 px-3 rounded-lg border border-slate-300 text-sm" />
          <input type="number" inputMode="numeric" min="0" value={expectedBags} onChange={(e) => setExpectedBags(e.target.value)} placeholder="Expected Bags" className="h-11 px-3 rounded-lg border border-slate-300 text-sm" />
          <button type="submit" className="touch-btn bg-fci-700 hover:bg-fci-800 text-white text-sm">Create Operation</button>
        </div>
      </SafeForm>

      {/* Active Operations List */}
      <div className="bg-white rounded-xl border border-slate-200 p-4">
        <h3 className="text-sm font-bold text-slate-800 mb-3">Existing {kind} Operations</h3>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
          {ops.map((o) => (
            <button
              key={o.id}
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
              <div className="text-xs text-slate-700 mt-1">
                Physical: <b>{o.actual_physical_bags}</b> / {o.expected_bags} bags
              </div>
            </button>
          ))}
        </div>
      </div>

      {/* Selected Operation Workspace */}
      <div className="flex gap-3 items-center no-print"><button disabled={operationPage === 0} onClick={() => setOperationPage((page) => page - 1)} className="px-3 py-2 border rounded disabled:opacity-40">Previous operations</button><span>Page {operationPage + 1}</span><button disabled={ops.length < 200} onClick={() => setOperationPage((page) => page + 1)} className="px-3 py-2 border rounded disabled:opacity-40">More operations</button></div>
      {selectedOp && (
        <div className="space-y-4">
          <div className="bg-white rounded-xl border border-slate-200 p-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="text-base font-bold text-slate-900">{selectedOp.operation_number} ({selectedOp.status})</h3>
              <p className="text-xs text-slate-600">
                Physical Bags: <b>{selectedOp.reconciliation?.physical_bags ?? 0}</b> | Total Handling Volume: <b>{selectedOp.reconciliation?.total_handling_activity_volume_bags ?? 0}</b> bag-handlings
              </p>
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
              <label className="cursor-pointer inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-300 text-xs font-medium hover:bg-slate-50">
                <Upload className="w-3.5 h-3.5" /> Import Excel (.xlsx)
                <input type="file" accept=".xlsx" className="hidden" onChange={handleExcelUpload} />
              </label>
            </div>
            <SafeForm onSubmit={handleAddWagon} className="flex flex-wrap gap-2">
              <input required value={wagonNo} onChange={(e) => setWagonNo(e.target.value)} placeholder="Wagon No (e.g. W001)" className="h-10 px-3 rounded-lg border border-slate-300 text-sm" />
              <input type="number" inputMode="numeric" min="0" value={wagonExpBags} onChange={(e) => setWagonExpBags(e.target.value)} placeholder="Expected Bags" className="h-10 px-3 rounded-lg border border-slate-300 text-sm w-36" />
              <button type="submit" className="h-10 px-4 rounded-lg bg-slate-800 text-white text-sm font-medium">Add Wagon</button>
            </SafeForm>
            <div className="overflow-x-auto">
              <table className="w-full text-xs border-collapse">
                <thead>
                  <tr className="bg-slate-100 text-left">
                    <th className="p-2 border">Wagon</th>
                    <th className="p-2 border">Expected</th>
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

          {/* Mobile-First Universal Handling Activity Entry */}
          <SafeForm onSubmit={handleQuickHandlingSubmit} className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h4 className="text-sm font-bold text-slate-800">Universal Handling Activity Entry</h4>
              <button type="button" onClick={repeatLast} className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-xs font-medium">
                <Repeat className="w-3.5 h-3.5" /> {t(lang, "repeatLast")}
              </button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              <select required value={txnActivityId} onChange={(e) => setTxnActivityId(e.target.value)} className="h-11 px-3 rounded-lg border border-slate-300 text-sm bg-white">
                <option value="">Select Handling Activity</option>
                {filteredActivities.map((a) => <option key={a.id} value={a.id}>{lang === "hi" && a.name_hi ? a.name_hi : a.name}</option>)}
              </select>
              <select value={txnWagonId} onChange={(e) => setTxnWagonId(e.target.value)} className="h-11 px-3 rounded-lg border border-slate-300 text-sm bg-white">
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
              <input value={txnSource} onChange={(e) => setTxnSource(e.target.value)} placeholder="Source Location" className="h-11 px-3 rounded-lg border border-slate-300 text-sm" />
              <input value={txnDest} onChange={(e) => setTxnDest(e.target.value)} placeholder="Destination Location" className="h-11 px-3 rounded-lg border border-slate-300 text-sm" />
              <input required type="number" inputMode="numeric" min="0" value={txnBags} onChange={(e) => setTxnBags(e.target.value)} placeholder="Actual Bags Handled" className="h-11 px-3 rounded-lg border border-slate-300 text-sm font-bold" />
              <label className="flex items-center gap-2 text-xs font-medium text-slate-700 px-2">
                <input type="checkbox" checked={recordPhysical} onChange={(e) => setRecordPhysical(e.target.checked)} className="w-4 h-4" />
                Count toward Physical Stock
              </label>
            </div>
            <button type="submit" className="touch-btn bg-fci-700 hover:bg-fci-800 text-white text-sm">{t(lang, "quickSave")} Activity</button>
          </SafeForm>

          {/* Gang-to-Wagon/Truck Multi-Allocation Workbench & Live Monitor */}
          <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
            <h4 className="text-sm font-bold text-slate-800 flex items-center gap-2">
              <Activity className="w-4 h-4 text-fci-700" /> Gang-to-Wagon &amp; Truck Allocation + Live Monitor
            </h4>
            <SafeForm onSubmit={handleAllocateGang} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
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
            </SafeForm>

            {liveRows.length > 0 && (
              <div className="overflow-x-auto">
                <table className="w-full text-xs border-collapse">
                  <thead>
                    <tr className="bg-slate-100 text-left">
                      <th className="p-2 border">Wagon</th>
                      <th className="p-2 border">Truck</th>
                      <th className="p-2 border">Gang</th>
                      <th className="p-2 border">Activity</th>
                      <th className="p-2 border">Planned</th>
                      <th className="p-2 border">Actual</th>
                      <th className="p-2 border">Balance</th>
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
                        <td className="p-2 border">{r.handling_activity}</td>
                        <td className="p-2 border">{r.planned_bags}</td>
                        <td className="p-2 border">{r.actual_bags}</td>
                        <td className="p-2 border">{r.balance_bags}</td>
                        <td className="p-2 border">
                          <span className={`px-2 py-0.5 rounded-full font-semibold ${
                            r.status === "COMPLETED" ? "bg-emerald-100 text-emerald-800" : r.status === "IN_PROGRESS" ? "bg-amber-100 text-amber-800" : "bg-slate-200 text-slate-700"
                          }`}>{r.status}</span>
                        </td>
                        <td className="p-2 border">
                          {r.status !== "COMPLETED" && (
                            <button onClick={() => completeAssignment(r)} className="px-2 py-1 rounded bg-emerald-700 text-white font-medium">Complete</button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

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
