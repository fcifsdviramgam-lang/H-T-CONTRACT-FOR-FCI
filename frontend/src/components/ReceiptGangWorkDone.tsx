import { useRef, useState, type FormEvent } from "react";
import { apiFetch } from "../services/api";

export type ReceiptGangWork = {
  id: number; wagon_number: string; truck_number?: string; gang_code: string; handling_activity: string; activity_code: string;
  planned_bags: number; actual_bags: number; status: string;
};
const boundaryWork = new Set(["WAGON_UNLOADING", "DIRECT_WAGON_TO_TRUCK", "WAGON_TO_PLATFORM_PILLING"]);
const field = "block w-full h-11 px-3 rounded-lg border border-slate-300 bg-white text-sm";

type WorkProps = { assignment: ReceiptGangWork; locked: boolean; onSaved: () => Promise<void>; onCancel: () => void };

function GangWorkDone({ assignment, locked, operationDate, kind, onSaved, onCancel }: WorkProps & {
  operationDate: string; kind: "RECEIPT" | "ISSUE";
}) {
  const issue = kind === "ISSUE";
  const today = new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
  const [actual, setActual] = useState("");
  const [workDate, setWorkDate] = useState(today);
  const [remarks, setRemarks] = useState("");
  const [physical, setPhysical] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef(false);

  async function save(event: FormEvent) {
    event.preventDefault();
    if (pending.current || locked) return;
    const bags = Number(actual);
    if (!/^\d+$/.test(actual) || !Number.isSafeInteger(bags) || bags < 1 || bags > 2147483647) {
      setError("Enter actual bags worked as a positive whole number."); return;
    }
    pending.current = true; setSaving(true); setError("");
    try {
      await apiFetch(`/api/v1/operations/allocations/${assignment.id}/${issue ? "issue" : "receipt"}-work`, { method: "POST", body: JSON.stringify({
        actual_bags: bags, work_date: workDate, ...(!issue ? { record_physical_movement: physical } : {}), remarks: remarks || null,
      }) });
      try { await onSaved(); } catch { setError(`Work saved. Reopen the ${issue ? "issue" : "receipt"} to refresh its work table before adding more work.`); }
    } catch (err) { setError(err instanceof Error ? err.message : "Could not save gang work. Retry the same entry."); }
    finally { pending.current = false; setSaving(false); }
  }

  return <form aria-label={issue ? "Record issue loading" : "Record receipt gang work done"} className="rounded-xl border border-fci-600 bg-fci-50 p-4 space-y-3" onSubmit={save}>
    <h5 className="font-bold text-sm">{issue ? "Record actual loading" : "Record work done"}</h5>
    <p className="text-sm">{issue ? "Truck" : "Wagon"} <b>{issue ? assignment.truck_number : assignment.wagon_number}</b> · Gang <b>{assignment.gang_code}</b> · {assignment.handling_activity} · {assignment.planned_bags} bags allotted</p>
    <fieldset disabled={saving || locked} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 disabled:opacity-60">
      <label className="text-xs font-medium">{issue ? "Actual bags loaded" : "Actual bags worked"}<input autoFocus className={field} type="number" inputMode="numeric" min="1" max="2147483647" step="1" required value={actual} onChange={(e) => setActual(e.target.value)} /></label>
      <label className="text-xs font-medium">Work date (IST)<input className={field} type="date" min={operationDate} max={today} required value={workDate} onChange={(e) => setWorkDate(e.target.value)} /></label>
      <label className="text-xs font-medium">Work remarks<input className={field} maxLength={500} value={remarks} onChange={(e) => setRemarks(e.target.value)} /></label>
      {!issue && boundaryWork.has(assignment.activity_code) && <label className="sm:col-span-2 lg:col-span-3 text-sm flex gap-2 items-start">
        <input type="checkbox" checked={physical} onChange={(e) => setPhysical(e.target.checked)} />Count these bags as physical receipt only if they have not already been counted.
      </label>}
      <p className="sm:col-span-2 lg:col-span-3 text-xs text-slate-600">{issue ? "Saving completes this allotment and records actual truck loading and one physical issue, pending administrator verification. Do not record the same loading again." : "Saving records the gang's actual handling and completes this allotment for administrator verification. Internal work does not add physical stock. If this work was already entered in Handling Activity Entry, do not save it again here."}</p>
      <button type="submit" className="touch-btn bg-fci-700 text-white text-sm">{saving ? "Saving…" : issue ? "Save Actual Loading" : "Save Work Done"}</button>
      <button type="button" className="touch-btn border text-sm" onClick={onCancel}>Cancel</button>
    </fieldset>
    {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
  </form>;
}

export function ReceiptGangWorkDone({ receiptDate, ...props }: WorkProps & { receiptDate: string }) {
  return <GangWorkDone {...props} operationDate={receiptDate} kind="RECEIPT" />;
}

export function IssueGangWorkDone({ issueDate, ...props }: WorkProps & { issueDate: string }) {
  return <GangWorkDone {...props} operationDate={issueDate} kind="ISSUE" />;
}
