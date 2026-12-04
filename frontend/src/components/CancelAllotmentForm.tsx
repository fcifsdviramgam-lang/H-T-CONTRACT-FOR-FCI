import { useRef, useState, type FormEvent } from "react";
import { apiFetch } from "../services/api";

export function CancelAllotmentForm({ assignment, onSaved, onClose }: {
  assignment: { id: number; gang_code: string; planned_bags: number; truck_number?: string; wagon_number?: string };
  onSaved: () => Promise<void>; onClose: () => void;
}) {
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef(false);
  async function cancel(event: FormEvent) {
    event.preventDefault();
    if (pending.current) return;
    if (reason.trim().length < 5) { setError("Enter a reason of at least 5 characters."); return; }
    pending.current = true; setSaving(true); setError("");
    try {
      await apiFetch(`/api/v1/operations/allocations/${assignment.id}/cancel`, {
        method: "POST", body: JSON.stringify({ reason: reason.trim() }),
      });
      try { await onSaved(); } catch { setError("Allotment cancelled. Refresh the operation to see its updated work table."); }
    } catch (err) { setError(err instanceof Error ? err.message : "Could not cancel this allotment."); }
    finally { pending.current = false; setSaving(false); }
  }
  return <form aria-label="Cancel unused allotment" onSubmit={cancel} className="rounded-xl border border-amber-300 bg-amber-50 p-4 space-y-3">
    <h4 className="font-bold text-sm">Cancel unused allotment</h4>
    <p className="text-sm">Gang {assignment.gang_code} · {assignment.wagon_number && assignment.wagon_number !== "-" ? `Wagon ${assignment.wagon_number} · ` : ""}
      {assignment.truck_number && assignment.truck_number !== "-" ? `Truck ${assignment.truck_number} · ` : ""}{assignment.planned_bags} bags allotted</p>
    <p className="text-xs text-slate-700">Use this only for work that has not been recorded. Cancellation keeps the allotment and reason in the audit history and does not change stock.</p>
    <fieldset disabled={saving} className="space-y-3">
      <label className="text-sm font-medium">Cancellation reason<textarea autoFocus required minLength={5} maxLength={500} value={reason}
        onChange={(event) => setReason(event.target.value)} className="block w-full rounded-lg border border-slate-300 p-2 text-sm" /></label>
      <div className="flex gap-2"><button type="submit" className="touch-btn bg-amber-700 text-white text-sm">{saving ? "Cancelling…" : "Cancel this allotment"}</button>
        <button type="button" className="touch-btn border text-sm" onClick={onClose}>Keep allotment</button></div>
    </fieldset>
    {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
  </form>;
}
