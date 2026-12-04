import { useEffect, useRef, useState, type FormEvent } from "react";
import { apiFetch } from "../services/api";

type StockEntry = { id: number; bags: number; weight_mt: string; created_at: string; recorded_by: string; remarks?: string };
type Transaction = { id: number; transaction_code: string; actual_bags: number; weight_mt: string;
  remarks?: string; is_physical_stock_event: boolean; physical_entry_id?: number | null };

export function TransactionCorrectionForm({ transaction, onSaved, onClose }: {
  transaction: Transaction; onSaved: () => Promise<void>; onClose: () => void;
}) {
  const [bags, setBags] = useState(String(transaction.actual_bags));
  const [weight, setWeight] = useState("");
  const [remarks, setRemarks] = useState(transaction.remarks || "");
  const [reason, setReason] = useState("");
  const [entries, setEntries] = useState<StockEntry[]>([]);
  const [entryId, setEntryId] = useState("");
  const needsStockReview = transaction.is_physical_stock_event && !transaction.physical_entry_id;
  const [loading, setLoading] = useState(needsStockReview);
  const [stockError, setStockError] = useState("");
  const [reload, setReload] = useState(0);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef(false);
  useEffect(() => {
    if (!needsStockReview) return;
    let active = true; setLoading(true); setStockError("");
    apiFetch<{ entries: StockEntry[] }>(`/api/v1/operations/transactions/${transaction.id}/stock-entries`, { cache: "no-store" })
      .then((result) => { if (active) setEntries(result.entries); })
      .catch((err) => { if (active) setStockError(err.message || "Could not load stock entries."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [transaction.id, needsStockReview, reload]);

  async function save(event: FormEvent) {
    event.preventDefault();
    if (pending.current) return;
    const actual = Number(bags);
    if (!/^\d+$/.test(bags) || !Number.isSafeInteger(actual) || actual > 2147483647 || reason.trim().length < 5) {
      setError("Enter a whole-number bag count and a correction reason of at least 5 characters."); return;
    }
    pending.current = true; setSaving(true); setError("");
    try {
      await apiFetch(`/api/v1/operations/transactions/${transaction.id}/authorize-correction`, { method: "POST", body: JSON.stringify({
        actual_bags: actual, weight_mt: weight || (actual === transaction.actual_bags ? transaction.weight_mt : undefined),
        remarks, reason: reason.trim(), physical_entry_id: entryId ? Number(entryId) : undefined,
      }) });
      try { await onSaved(); } catch { setError("Correction saved. Refresh the operation to see the updated quantities."); }
    } catch (err) { setError(err instanceof Error ? err.message : "Could not save this correction."); }
    finally { pending.current = false; setSaving(false); }
  }
  return <form aria-label="Authorize transaction correction" onSubmit={save} className="rounded-xl border border-amber-300 bg-amber-50 p-4 space-y-3">
    <h4 className="font-bold text-sm">Correct {transaction.transaction_code}</h4>
    <p className="text-sm">Current: {transaction.actual_bags} bags · {transaction.weight_mt} MT. {transaction.is_physical_stock_event
      ? "The linked physical stock entry and movement totals will be corrected together." : "This corrects handling quantities without changing physical stock."}</p>
    {stockError && <p role="alert" className="text-sm text-red-700">{stockError} <button type="button" onClick={() => setReload((value) => value + 1)} className="underline">Reload stock entries</button></p>}
    <fieldset disabled={saving || loading || !!stockError} className="grid gap-3 sm:grid-cols-2 disabled:opacity-60">
      <label className="text-sm">Corrected bags<input autoFocus required type="number" min="0" max="2147483647" step="1" value={bags} onChange={(e) => setBags(e.target.value)} className="block w-full rounded-lg border p-2" /></label>
      <label className="text-sm">Weight override (MT, optional)<input type="number" min="0" step="0.0001" value={weight} onChange={(e) => setWeight(e.target.value)} className="block w-full rounded-lg border p-2" /></label>
      <p className="sm:col-span-2 text-xs text-slate-600">Leave weight blank to calculate weight for a changed bag count. If bags are unchanged, the recorded weight is retained.</p>
      {needsStockReview && <div className="sm:col-span-2 text-sm"><label>Matching stock entry<select aria-describedby="stock-entry-help" value={entryId} onChange={(e) => setEntryId(e.target.value)} className="block w-full rounded-lg border p-2">
        <option value="">Automatically match only when unique</option>{entries.map((entry) => <option key={entry.id} value={entry.id}>Entry #{entry.id} · {entry.bags} bags · {entry.weight_mt} MT · {entry.recorded_by} · {new Date(entry.created_at + (/[zZ]|[+-]\d\d:\d\d$/.test(entry.created_at) ? "" : "Z")).toLocaleString("en-IN", { timeZone: "Asia/Kolkata" })}</option>)}
      </select></label><p id="stock-entry-help" className="mt-1 text-xs text-slate-600">For older records, reconcile against the stock register before selecting an entry. Matching bag counts alone may not identify the original load.</p></div>}
      <label className="text-sm">Correction remarks<textarea maxLength={2500} value={remarks} onChange={(e) => setRemarks(e.target.value)} className="block w-full rounded-lg border p-2" /></label>
      <label className="text-sm">Reason for correction<textarea required minLength={5} maxLength={1000} value={reason} onChange={(e) => setReason(e.target.value)} className="block w-full rounded-lg border p-2" /></label>
      <button type="submit" className="touch-btn bg-amber-700 text-white text-sm">{saving ? "Saving…" : "Save Authorized Correction"}</button>
    </fieldset>
    <button type="button" disabled={saving} onClick={onClose} className="touch-btn border text-sm">Close correction</button>
    {loading && <p role="status" className="text-sm">Loading stock entries…</p>}
    {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
  </form>;
}
