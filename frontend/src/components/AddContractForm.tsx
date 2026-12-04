import { useRef, useState, type FormEvent } from "react";
import { apiFetch } from "../services/api";
import type { MasterBundle } from "../types";

const blank = { contract_number: "", contractor_id: "", depot_id: "", contract_type: "HTC",
  commencement_date: "", expiry_date: "", work_order_reference: "" };
const field = "block w-full h-10 px-3 rounded-lg border border-slate-300 bg-white text-sm";

export function AddContractForm({ masters, onSaved }: { masters: MasterBundle; onSaved: () => Promise<void> | void }) {
  const [form, setForm] = useState(blank);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const [notice, setNotice] = useState("");
  const inFlight = useRef(false);
  const set = (key: keyof typeof blank, value: string) => setForm((previous) => ({ ...previous, [key]: value }));
  const canAdd = !!masters.contractors.length && !!masters.depots.length;

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (inFlight.current || !canAdd) return;
    setProblem("");
    setNotice("");
    if (!form.contract_number.trim() || !form.contractor_id || !form.depot_id ||
        !form.commencement_date || !form.expiry_date || form.expiry_date < form.commencement_date) {
      setProblem("Enter the contract number, contractor, depot, and valid dates from the work order.");
      return;
    }
    inFlight.current = true;
    setBusy(true);
    try {
      const saved = await apiFetch<{ id: number; contract_number: string }>("/api/v1/contracts", {
        method: "POST",
        body: JSON.stringify({
          ...form,
          contract_number: form.contract_number.trim(),
          contractor_id: Number(form.contractor_id),
          depot_id: Number(form.depot_id),
          work_order_reference: form.work_order_reference.trim() || null,
        }),
      });
      setForm(blank);
      setNotice(`Saved ${saved.contract_number}. Open Receipt or Issue Operation and choose it from the Contract list.`);
      try { await onSaved(); } catch { setProblem("Contract saved. Use Refresh master data in Receipt or Issue Operation if it is not listed."); }
    } catch (error) {
      setProblem(error instanceof Error ? error.message : "Could not save the contract.");
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  return (
    <form onSubmit={save} className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
      <h3 className="font-bold text-sm text-slate-900">Add Contract</h3>
      <p className="text-xs text-slate-600">Use the dates on the awarded work order. This adds the contract for operations; it does not configure billing rates.</p>
      {!canAdd && <p role="status" className="text-sm text-amber-800">Add a contractor and a depot in Masters first.</p>}
      <fieldset disabled={!canAdd || busy} className="grid gap-3 sm:grid-cols-2 disabled:opacity-60">
        <label className="text-xs font-medium text-slate-700">Contract number<input className={field} required maxLength={80} value={form.contract_number} onChange={(e) => set("contract_number", e.target.value)} /></label>
        <label className="text-xs font-medium text-slate-700">Contractor<select className={field} required value={form.contractor_id} onChange={(e) => set("contractor_id", e.target.value)}>
          <option value="">Select contractor</option>{masters.contractors.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select></label>
        <label className="text-xs font-medium text-slate-700">Depot<select className={field} required value={form.depot_id} onChange={(e) => set("depot_id", e.target.value)}>
          <option value="">Select depot</option>{masters.depots.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
        </select></label>
        <label className="text-xs font-medium text-slate-700">Contract type<select className={field} value={form.contract_type} onChange={(e) => set("contract_type", e.target.value)}>
          <option value="HTC">Handling &amp; Transport</option><option>Handling Only</option><option>Transport Only</option><option>Railhead HTC</option>
        </select></label>
        <label className="text-xs font-medium text-slate-700">Commencement date<input type="date" required className={field} value={form.commencement_date} onChange={(e) => set("commencement_date", e.target.value)} /></label>
        <label className="text-xs font-medium text-slate-700">Expiry date<input type="date" required min={form.commencement_date || undefined} className={field} value={form.expiry_date} onChange={(e) => set("expiry_date", e.target.value)} /></label>
        <label className="text-xs font-medium text-slate-700 sm:col-span-2">Work order reference (optional)<input className={field} maxLength={120} value={form.work_order_reference} onChange={(e) => set("work_order_reference", e.target.value)} /></label>
        <button type="submit" className="touch-btn bg-fci-700 text-white text-sm sm:col-span-2">{busy ? "Saving…" : "Save Contract"}</button>
      </fieldset>
      {problem && <p role="alert" className="text-sm text-red-700">{problem}</p>}
      {notice && <p role="status" className="text-sm text-emerald-800">{notice}</p>}
    </form>
  );
}
