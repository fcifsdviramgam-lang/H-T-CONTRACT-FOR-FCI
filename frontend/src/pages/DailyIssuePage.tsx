import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { apiFetch } from "../services/api";
import { operationContractProblem, selectableOperationContracts } from "../services/operationContracts";
import type { AuthUser, MasterBundle } from "../types";
import { IssueGangWorkDone, type ReceiptGangWork } from "../components/ReceiptGangWorkDone";
import { CancelAllotmentForm } from "../components/CancelAllotmentForm";
import { TransactionCorrectionForm } from "../components/TransactionCorrectionForm";

type Issue = { id: number; operation_number: string; operation_date: string; depot_id: number; depot_name?: string;
  contractor_id: number; contract_number?: string; commodity_name?: string; actual_physical_bags: number;
  status: string; is_locked: boolean; reused?: boolean; unfinished_work?: { truck_trips: number } };
type Gang = { id: number; gang_code: string; gang_name: string; contractor_id: number; assigned_depot_id?: number | null; availability_status: string };
type Truck = { id: number; registration_number: string; contractor_id: number; status: string };
type Entry = { id: number; transaction_code: string; activity_code: string; truck_id?: number; truck_number?: string;
  gang_id?: number; gang_code?: string; actual_bags: number; approval_status: string; weight_mt: string;
  is_physical_stock_event: boolean; physical_entry_id?: number | null; remarks?: string };
const field = "block w-full h-11 px-3 rounded-lg border border-slate-300 bg-white text-sm";
const card = "bg-white rounded-xl border border-slate-200 p-4 space-y-3";
const todayIst = () => new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());

export function DailyIssuePage({ user, masters, onRefreshMasters }: {
  user: AuthUser; masters: MasterBundle; onRefreshMasters: () => Promise<void>;
}) {
  const [day, setDay] = useState(todayIst);
  const [contractId, setContractId] = useState("");
  const [depotId, setDepotId] = useState("");
  const [commodityId, setCommodityId] = useState("");
  const [issues, setIssues] = useState<Issue[]>([]);
  const [selected, setSelected] = useState<Issue | null>(null);
  const [entries, setEntries] = useState<Entry[]>([]);
  const [workRows, setWorkRows] = useState<ReceiptGangWork[]>([]);
  const [selectedWork, setSelectedWork] = useState<ReceiptGangWork | null>(null);
  const [cancelWork, setCancelWork] = useState<ReceiptGangWork | null>(null);
  const [correctionTxn, setCorrectionTxn] = useState<Entry | null>(null);
  const [gangs, setGangs] = useState<Gang[]>([]);
  const [trucks, setTrucks] = useState<Truck[]>([]);
  const [gangId, setGangId] = useState("");
  const [truckId, setTruckId] = useState("");
  const [bags, setBags] = useState("");
  const [creating, setCreating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [workflowBusy, setWorkflowBusy] = useState(false);
  const [dayLoading, setDayLoading] = useState(false);
  const [selectionLoading, setSelectionLoading] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const mutationPending = useRef(false);
  const dayRequest = useRef(0);
  const selectionRequest = useRef(0);
  const activeDay = useRef(day);
  activeDay.current = day;
  const busy = creating || saving || workflowBusy || selectedWork !== null || cancelWork !== null || correctionTxn !== null;
  const contracts = selectableOperationContracts(masters);
  const contract = contracts.find((c) => String(c.id) === contractId);
  const contractProblem = contract ? operationContractProblem(contract, depotId, String(contract.contractor_id), day) : "";
  const gangOptions = gangs.filter((g) => selected && g.contractor_id === selected.contractor_id
    && (g.assigned_depot_id == null || g.assigned_depot_id === selected.depot_id) && g.availability_status !== "INACTIVE");
  const truckOptions = trucks.filter((t) => selected && t.contractor_id === selected.contractor_id && t.status !== "UNAVAILABLE");
  const loads = entries.filter((entry) => entry.activity_code === "GODOWN_TO_TRUCK_LOADING"
    && entry.truck_id && entry.gang_id && entry.approval_status !== "CANCELLED");
  const allotments = workRows.filter((row) => row.activity_code === "GODOWN_TO_TRUCK_LOADING");
  const pendingTrips = selected?.unfinished_work?.truck_trips ?? 0;
  const pendingAllotments = workRows.filter((row) => ["ASSIGNED", "IN_PROGRESS"].includes(row.status)).length;
  const loadingActivity = masters.activityTypes.find((activity) => activity.code === "GODOWN_TO_TRUCK_LOADING"
    && (activity.category === "ISSUE" || activity.category === "BOTH"));

  const loadResources = useCallback(async () => {
    const [g, t] = await Promise.all([apiFetch<Gang[]>("/api/v1/labour/gangs"), apiFetch<Truck[]>("/api/v1/trucks")]);
    setGangs(g); setTrucks(t);
  }, []);
  const loadDay = useCallback(async () => {
    const request = ++dayRequest.current;
    setDayLoading(true);
    try {
      const rows = await apiFetch<Issue[]>(`/api/v1/operations?operation_kind=ISSUE&operation_date=${day}`, { cache: "no-store" });
      if (request === dayRequest.current && activeDay.current === day) setIssues(rows);
    } finally { if (request === dayRequest.current) setDayLoading(false); }
  }, [day]);

  useEffect(() => {
    void Promise.all([loadResources(), onRefreshMasters()]).catch((e) => setError(e.message || "Could not refresh Master data."));
  }, [loadResources, onRefreshMasters]);
  useEffect(() => {
    selectionRequest.current += 1;
    setSelected(null); setEntries([]); setWorkRows([]); setSelectedWork(null); setCancelWork(null); setCorrectionTxn(null); setIssues([]); setGangId(""); setTruckId(""); setBags("");
    setSelectionLoading(false); setNotice(""); setError("");
    void loadDay().catch((e) => setError(e.message || "Could not load daily issues."));
  }, [loadDay]);

  async function openIssue(issue: Issue, resetForm = true) {
    const request = ++selectionRequest.current;
    setSelectionLoading(true);
    if (resetForm) {
      setSelected(null); setEntries([]); setWorkRows([]); setSelectedWork(null); setCancelWork(null); setCorrectionTxn(null); setGangId(""); setTruckId(""); setBags("");
    }
    try {
      const [detail, transactions, work] = await Promise.all([
        apiFetch<Issue>(`/api/v1/operations/${issue.id}`, { cache: "no-store" }),
        apiFetch<Entry[]>(`/api/v1/operations/${issue.id}/transactions`, { cache: "no-store" }),
        apiFetch<ReceiptGangWork[]>(`/api/v1/operations/${issue.id}/live-monitor`, { cache: "no-store" }),
      ]);
      if (request === selectionRequest.current && activeDay.current === detail.operation_date) {
        setSelected(detail); setEntries(transactions); setWorkRows(work);
      }
    } finally { if (request === selectionRequest.current) setSelectionLoading(false); }
  }

  async function createDay(event: FormEvent) {
    event.preventDefault();
    if (user.role !== "ADMIN" || mutationPending.current) return;
    setError(""); setNotice("");
    if (!contract || !depotId || !commodityId || contractProblem) {
      setError(contractProblem || "Select a contract, depot and commodity for this date."); return;
    }
    mutationPending.current = true; setCreating(true);
    try {
      const issue = await apiFetch<Issue>("/api/v1/operations/daily-issue", { method: "POST", body: JSON.stringify({
        operation_date: day, depot_id: Number(depotId), contract_id: contract.id, commodity_id: Number(commodityId),
      }) });
      setNotice(`${issue.reused ? "Opened" : "Created"} ${issue.operation_number}. Allot the gang, truck and bags below.`);
      try { await loadDay(); await openIssue(issue); }
      catch { setError("Daily issue saved. Refresh the day and reopen it to add loading entries."); }
    } catch (e) { setError(e instanceof Error ? e.message : "Could not open the daily issue."); }
    finally { mutationPending.current = false; setCreating(false); }
  }

  async function allotWork(event: FormEvent) {
    event.preventDefault();
    if (!selected || selected.operation_date !== day || selected.is_locked || selectionLoading || selectedWork || mutationPending.current) return;
    setError(""); setNotice("");
    const quantity = Number(bags);
    if (!loadingActivity || !gangOptions.some((g) => String(g.id) === gangId) || !truckOptions.some((t) => String(t.id) === truckId)
      || !/^\d+$/.test(bags) || !Number.isSafeInteger(quantity) || quantity < 1 || quantity > 2147483647) {
      setError("Select a gang and truck, and enter allotted bags as a positive whole number."); return;
    }
    mutationPending.current = true; setSaving(true);
    try {
      await apiFetch(`/api/v1/operations/${selected.id}/issue-truck-assignments`, { method: "POST", body: JSON.stringify({
        gang_id: Number(gangId), truck_id: Number(truckId), planned_bags: quantity, activity_type_id: loadingActivity.id,
      }) });
      setNotice(`Allotted ${quantity} bags. Record actual loading when the gang finishes.`); setBags("");
      try {
        await openIssue(selected, false); await loadDay(); await loadResources();
      } catch { setError("Allotment saved. Refresh the day to see it in the work table."); }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save the allotment. Refresh the day and check its work table.");
      try { await openIssue(selected, false); } catch { /* Keep the entered bags for retry. */ }
    }
    finally { mutationPending.current = false; setSaving(false); }
  }

  async function workflow(action: string) {
    if (!selected || mutationPending.current) return;
    mutationPending.current = true; setWorkflowBusy(true); setError(""); setNotice("");
    try {
      await apiFetch(`/api/v1/operations/${selected.id}/workflow`, { method: "POST", body: JSON.stringify({ action }) });
      setNotice(action === "SUBMITTED" ? "Daily issue submitted for verification." : `Daily issue ${action.toLowerCase()}.`);
      await loadDay(); await openIssue(selected);
    } catch (e) { setError(e instanceof Error ? e.message : "Could not update the daily issue."); }
    finally { mutationPending.current = false; setWorkflowBusy(false); }
  }

  return <div className="space-y-5">
    <section className="rounded-xl border border-fci-600/20 bg-fci-50 p-4 flex flex-wrap items-center justify-between gap-3">
      <div><h1 className="text-xl font-bold text-fci-900">Daily Issue Operation</h1>
        <p className="text-sm text-fci-900 mt-1">{user.role === "ADMIN" ? "Create the day’s issue for users to allot gangs, trucks and bags, then record actual loading." : "Select an issue created by your administrator, allot a gang, truck and bags, then record actual loading."}</p></div>
      <label className="text-xs font-semibold text-slate-700">Issue date (IST)
        <input aria-label="Issue date (IST)" type="date" required value={day} disabled={busy} className={field} onChange={(e) => { if (e.target.value) setDay(e.target.value); }} />
      </label>
    </section>
    {error && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</p>}
    {notice && <p role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">{notice}</p>}

    {user.role === "ADMIN" && <form aria-label="Open daily issue" className={card} onSubmit={createDay}>
      <h2 className="font-bold text-sm">1. Open daily issue</h2>
      <fieldset disabled={busy} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 disabled:opacity-60">
        <label className="text-xs font-medium">Contract<select aria-label="Daily issue contract" className={field} required value={contract ? contractId : ""} onChange={(e) => {
          setContractId(e.target.value);
          const c = contracts.find((item) => String(item.id) === e.target.value);
          if (c?.depot_id != null) setDepotId(String(c.depot_id));
          else if (masters.depots.length === 1) setDepotId(String(masters.depots[0].id));
        }}><option value="">Select contract</option>{contracts.map((c) => <option key={c.id} value={c.id}>{c.contract_number}</option>)}</select></label>
        <label className="text-xs font-medium">Depot<select className={field} required value={depotId} onChange={(e) => setDepotId(e.target.value)}>
          <option value="">Select depot</option>{masters.depots.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</select></label>
        <label className="text-xs font-medium">Commodity<select className={field} required value={commodityId} onChange={(e) => setCommodityId(e.target.value)}>
          <option value="">Select commodity</option>{masters.commodities.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
        <button type="submit" className="touch-btn bg-fci-700 text-white text-sm self-end">{creating ? "Opening…" : "Create / Open Daily Issue"}</button>
      </fieldset>
      {contract && <p className="text-xs text-slate-600">Contractor: {masters.contractors.find((c) => c.id === contract.contractor_id)?.name}</p>}
      {contractProblem && <p role="status" className="text-sm text-amber-800">{contractProblem}</p>}
      <p className="text-xs text-slate-600">The same date, depot, contract and commodity reopen the existing daily operation.</p>
    </form>}

    <section className={card} aria-label="Issues for selected date">
      <div className="flex flex-wrap justify-between gap-2"><h2 className="text-sm font-bold">Issues for {day}</h2>
        <button type="button" disabled={busy || dayLoading} className="text-sm text-fci-700 underline" onClick={() => {
          setError(""); void Promise.all([loadDay(), loadResources(), onRefreshMasters(), ...(selected ? [openIssue(selected, false)] : [])]).catch((e) => setError(e.message));
        }}>Refresh day</button></div>
      {dayLoading ? <p className="text-sm text-slate-500">Loading daily issues…</p> : !issues.length ? <p className="text-sm text-slate-500">{user.role === "ADMIN" ? "No issues recorded for this date. Open a daily issue above." : "No administrator-created issues are available for this date and your assigned depots. Contact your administrator."}</p> :
        <div className="grid gap-2 md:grid-cols-2 lg:grid-cols-3">{issues.map((issue) => <button type="button" key={issue.id} disabled={busy}
          onClick={() => { setError(""); void openIssue(issue).catch((e) => setError(e.message)); }}
          className={`rounded-xl border p-3 text-left text-sm ${selected?.id === issue.id ? "border-fci-600 bg-fci-50" : "border-slate-200"}`}>
          <span className="block font-bold">{issue.operation_number}</span><span className="block text-slate-600">{issue.depot_name} · {issue.commodity_name}</span>
          <span className="block text-xs text-slate-500">{issue.contract_number} · {issue.status}</span>
          <span className="block mt-1 font-medium">{issue.actual_physical_bags} bags issued</span>
        </button>)}</div>}
    </section>

    {selectionLoading && <p role="status" className="text-sm text-slate-500">Opening loading entries…</p>}
    {selected && <section className={card}>
      <div className="flex flex-wrap items-center justify-between gap-3"><div><h2 className="font-bold">{selected.operation_number}</h2>
        <p className="text-sm text-slate-600">{selected.operation_date} · {selected.depot_name} · {selected.commodity_name} · {selected.status}</p></div>
        <div className="flex gap-5 text-sm"><p><b className="block text-lg">{allotments.filter((row) => row.status !== "CANCELLED").reduce((sum, row) => sum + row.planned_bags, 0)}</b>Bags allotted</p>
          <p><b className="block text-lg text-fci-800">{loads.reduce((sum, entry) => sum + entry.actual_bags, 0)}</b>Bags loaded</p>
          <p><b className="block text-lg">{loads.length}</b>Loading entries</p></div></div>
      <form aria-label="Allot issue gang and truck" onSubmit={allotWork} className="border-t pt-3 space-y-3">
        <h3 className="text-sm font-semibold">2. Allot gang, truck and bags</h3>
        <p className="text-xs text-slate-600">Save planned loading for this gang and truck. Allotting bags does not record actual loading or change stock.</p>
        {selected.is_locked && <p role="status" className="text-sm text-amber-800">This issue is locked. Ask your administrator to return it for correction.</p>}
        {!gangOptions.length && <p role="status" className="text-sm text-amber-800">Add an active gang for this contractor and depot in Labour Management.</p>}
        {!truckOptions.length && <p role="status" className="text-sm text-amber-800">Add an active truck for this contractor in Truck Management.</p>}
        {!loadingActivity && <p role="status" className="text-sm text-amber-800">Truck loading activity is unavailable. Refresh Master data or contact your administrator.</p>}
        <fieldset disabled={busy || selectionLoading || selected.is_locked || !gangOptions.length || !truckOptions.length || !loadingActivity} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 disabled:opacity-60">
          <label className="text-xs font-medium">Gang<select className={field} required value={gangId} onChange={(e) => setGangId(e.target.value)}>
            <option value="">Select gang</option>{gangOptions.map((g) => <option key={g.id} value={g.id}>{g.gang_code} – {g.gang_name}</option>)}</select></label>
          <label className="text-xs font-medium">Truck<select className={field} required value={truckId} onChange={(e) => setTruckId(e.target.value)}>
            <option value="">Select truck</option>{truckOptions.map((t) => <option key={t.id} value={t.id}>{t.registration_number}</option>)}</select></label>
          <label className="text-xs font-medium">Allotted bags<input className={field} required type="number" inputMode="numeric" min="1" max="2147483647" step="1" value={bags} onChange={(e) => setBags(e.target.value)} /></label>
          <button type="submit" className="touch-btn bg-fci-700 text-white text-sm self-end">{saving ? "Saving…" : "Allot Gang and Truck"}</button>
        </fieldset>
      </form>
      {pendingTrips > 0 && <p role="status" className="text-sm text-amber-800">{pendingTrips} truck trip(s) are still active. Finish them in Truck Management before submitting or approving.</p>}
      {pendingAllotments > 0 && <p role="status" className="text-sm text-amber-800">{pendingAllotments} unfinished allotment(s). Record actual work or cancel unused allotments before submitting or approving.</p>}
      {cancelWork && <CancelAllotmentForm key={cancelWork.id} assignment={cancelWork} onClose={() => setCancelWork(null)} onSaved={async () => {
        await openIssue(selected, false); await loadDay(); await loadResources(); setCancelWork(null);
        setNotice("Unused allotment cancelled. No stock was changed.");
      }} />}
      {selectedWork && <IssueGangWorkDone key={`${selected.id}-${selectedWork.id}`} assignment={selectedWork} locked={selected.is_locked}
        issueDate={selected.operation_date} onCancel={() => setSelectedWork(null)} onSaved={async () => {
          await openIssue(selected, false); await loadDay(); await loadResources();
          setSelectedWork(null); setNotice("Actual loading recorded and allotment completed. Ready for administrator verification.");
        }} />}
      <div className="overflow-x-auto"><table aria-label="Issue gang and truck allotments" className="w-full text-sm text-left border-collapse">
        <thead><tr className="bg-slate-100"><th className="p-2 border">Gang</th><th className="p-2 border">Truck</th>
          <th className="p-2 border">Allotted bags</th><th className="p-2 border">Actual bags loaded</th><th className="p-2 border">Remaining bags</th>
          <th className="p-2 border">Status</th><th className="p-2 border">Action</th></tr></thead>
        <tbody>{allotments.length ? allotments.map((row) => <tr key={row.id}>
          <td className="p-2 border">{row.gang_code}</td><td className="p-2 border">{row.truck_number}</td>
          <td className="p-2 border">{row.planned_bags}</td><td className="p-2 border">{row.actual_bags}</td><td className="p-2 border">{row.status === "CANCELLED" ? 0 : Math.max(0, row.planned_bags - row.actual_bags)}</td>
          <td className="p-2 border">{row.status}</td><td className="p-2 border">{["ASSIGNED", "IN_PROGRESS"].includes(row.status) && <button type="button"
            disabled={busy || selectionLoading || selected.is_locked} onClick={() => setSelectedWork(row)} className="touch-btn bg-fci-700 text-white text-xs disabled:opacity-50">Record actual loading</button>}
            {["ASSIGNED", "IN_PROGRESS"].includes(row.status) && row.actual_bags === 0 && <button type="button" disabled={busy || selected.is_locked}
              onClick={() => setCancelWork(row)} className="touch-btn border text-xs disabled:opacity-50">Cancel allotment</button>}</td>
        </tr>) : <tr><td colSpan={7} className="p-3 border text-slate-500">No allotments yet. Allot a gang, truck and bags above.</td></tr>}</tbody>
      </table></div>
      {correctionTxn && user.role === "ADMIN" && <TransactionCorrectionForm key={correctionTxn.id} transaction={correctionTxn} onClose={() => setCorrectionTxn(null)}
        onSaved={async () => { await openIssue(selected, false); await loadDay(); setCorrectionTxn(null); setNotice("Authorized loading correction saved with revision history."); }} />}
      <div className="overflow-x-auto"><table aria-label="Daily loading entries" className="w-full text-sm text-left border-collapse">
        <thead><tr className="bg-slate-100"><th className="p-2 border">Entry</th><th className="p-2 border">Gang</th><th className="p-2 border">Truck</th><th className="p-2 border">Bags loaded</th><th className="p-2 border">Verification</th>{user.role === "ADMIN" && <th className="p-2 border">Correction</th>}</tr></thead>
        <tbody>{loads.length ? loads.map((entry) => <tr key={entry.id}><td className="p-2 border">{entry.transaction_code}</td><td className="p-2 border">{entry.gang_code}</td>
          <td className="p-2 border">{entry.truck_number}</td><td className="p-2 border font-semibold">{entry.actual_bags}</td><td className="p-2 border">{entry.approval_status}</td>
          {user.role === "ADMIN" && <td className="p-2 border"><button type="button" disabled={busy} onClick={() => setCorrectionTxn(entry)} className="touch-btn border text-xs disabled:opacity-50">Correct loading</button></td>}</tr>)
          : <tr><td colSpan={user.role === "ADMIN" ? 6 : 5} className="p-3 border text-slate-500">No loading entries yet.</td></tr>}</tbody>
      </table></div>
      <div className="flex flex-wrap gap-2 border-t pt-3">
        <button type="button" disabled={busy || selected.is_locked || !loads.length || pendingAllotments > 0 || pendingTrips > 0} onClick={() => void workflow("SUBMITTED")} className="touch-btn bg-sky-700 text-white text-sm disabled:opacity-50">Submit Day for Verification</button>
        {user.role === "ADMIN" && <>
          <button type="button" disabled={busy || selected.is_locked || !loads.length || pendingAllotments > 0 || pendingTrips > 0} onClick={() => void workflow("APPROVED")} className="touch-btn bg-emerald-700 text-white text-sm disabled:opacity-50">Approve Day</button>
          <button type="button" disabled={busy} onClick={() => void workflow("RETURNED")} className="touch-btn border text-sm disabled:opacity-50">Return for Correction</button>
        </>}
      </div>
    </section>}
  </div>;
}
