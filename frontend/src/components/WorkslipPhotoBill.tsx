import { useEffect, useRef, useState, type FormEvent } from "react";
import { apiFetch } from "../services/api";

type Review = {
  workslip_number: string; workslip_date: string; contractor_name: string; contract_number: string;
  depot_name: string; period_from: string; period_to: string; bill_date: string; total_bags: number;
  gross_amount: string; gst_percent: string; gst_amount: string; tds_percent: string; tds_amount: string;
  net_payable_amount: string; review_key: string;
  items: Array<{ id: number; description: string; quantity: string; unit: string; rate: string; amount: string;
    schedule_item_number: string | null; bags: number; weight_mt: string }>;
};

type Draft = { bill_number: string; net_payable_amount: string };
const fileLimit = 5 * 1024 * 1024;
const button = "touch-btn bg-fci-700 text-white text-sm disabled:opacity-50";

export function WorkslipPhotoBill({ onGenerated }: { onGenerated: () => Promise<void> }) {
  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState("");
  const [number, setNumber] = useState("");
  const [references, setReferences] = useState<string[]>([]);
  const [review, setReview] = useState<Review | null>(null);
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState<"scan" | "review" | "save" | "">("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const pending = useRef(false);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!file) {
      setPreviewUrl("");
      return;
    }
    const url = URL.createObjectURL(file);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  function resetReview(value: string) {
    setNumber(value);
    setReview(null);
    setConfirmed(false);
    setError("");
    setNotice("");
  }

  async function action(step: "scan" | "review" | "save", execute: () => Promise<void>) {
    if (pending.current) return;
    pending.current = true;
    setBusy(step);
    setError("");
    setNotice("");
    try {
      await execute();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not complete this step.");
      if (step === "save") setConfirmed(false);
    } finally {
      pending.current = false;
      setBusy("");
    }
  }

  function scan() {
    if (!file) return;
    void action("scan", async () => {
      setReview(null);
      setConfirmed(false);
      setReferences([]);
      const body = new FormData();
      body.set("file", file);
      const result = await apiFetch<{ references: string[] }>("/api/v1/bills/photo/scan", { method: "POST", body });
      setReferences(result.references);
      if (result.references.length === 1) setNumber(result.references[0]);
      if (!result.references.length) setNotice("No workslip number was clear enough. Type the number from the photo.");
      else if (result.references.length > 1) setNotice("Several numbers were found. Choose the one printed on this workslip.");
      else setNotice("Check the detected number against the photo before reviewing.");
    });
  }

  function lookup(event: FormEvent) {
    event.preventDefault();
    if (!file || !number.trim()) return;
    void action("review", async () => {
      setReview(null);
      setConfirmed(false);
      const result = await apiFetch<Review>(`/api/v1/bills/photo/review?number=${encodeURIComponent(number.trim())}`);
      setReview(result);
    });
  }

  function generate() {
    if (!review || !file || !confirmed) return;
    void action("save", async () => {
      const draft = await apiFetch<Draft>("/api/v1/bills/photo/generate", {
        method: "POST",
        body: JSON.stringify({ number: review.workslip_number, review_key: review.review_key, confirmed: true }),
      });
      setReview(null);
      setConfirmed(false);
      setNumber("");
      setFile(null);
      setReferences([]);
      if (input.current) input.current.value = "";
      setNotice(`Draft ${draft.bill_number} created. Net payable: ₹${draft.net_payable_amount}. It has not been approved or paid.`);
      try { await onGenerated(); } catch { setError("Draft saved. Reopen Bill Management to refresh the bill list."); }
    });
  }

  return (
    <section aria-label="Draft bill from workslip photo" className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
      <h3 className="font-bold text-sm text-slate-800">Draft bill from workslip photo</h3>
      <p className="text-sm text-slate-600">
        Upload a JPEG or PNG up to 5 MB. The app reads the workslip number, not the amount.
        Quantities and rates come from the matching approved workslip in the app. Photos are processed here and not saved.
      </p>
      <label htmlFor="workslip-photo" className="block text-sm font-medium">Workslip photo</label>
      <input id="workslip-photo" ref={input} type="file" accept="image/jpeg,image/png" disabled={!!busy}
        className="block max-w-full text-sm" onChange={(event) => {
          const next = event.currentTarget.files?.[0] ?? null;
          resetReview("");
          setReferences([]);
          if (next && (!["image/jpeg", "image/png"].includes(next.type) || next.size > fileLimit || next.size === 0)) {
            setFile(null);
            event.currentTarget.value = "";
            setError("Choose a JPEG or PNG photo up to 5 MB.");
          } else setFile(next);
        }} />
      {file && <>
        {previewUrl && <img src={previewUrl} alt="Uploaded workslip for comparison" className="block max-w-full max-h-64 rounded border object-contain" />}
        <button className={button} disabled={!!busy} type="button" onClick={scan}>
          {busy === "scan" ? "Reading photo…" : "Read workslip number"}
        </button>
        {references.length > 1 && <div className="flex flex-wrap gap-2" aria-label="Photo reference suggestions">
          {references.map((ref) => <button key={ref} className="rounded border px-2 py-1 text-sm" disabled={!!busy}
            type="button" onClick={() => resetReview(ref)}>{ref}</button>)}
        </div>}
        <form className="flex flex-wrap gap-2 items-end" onSubmit={lookup}>
          <label className="text-sm font-medium">Workslip number
            <input type="text" required maxLength={60} value={number} disabled={!!busy}
              onChange={(event) => resetReview(event.target.value)}
              className="block w-full min-h-10 px-2 rounded-lg border font-mono" placeholder="WS-YYYYMMDD-0001" />
          </label>
          <button type="submit" className={button} disabled={!!busy || !number.trim()}>
            {busy === "review" ? "Looking up…" : "Review draft bill"}
          </button>
        </form>
      </>}
      {review && <div className="space-y-3 border-t border-slate-200 pt-3">
        <p className="font-semibold text-sm">Approved workslip {review.workslip_number} · {review.workslip_date}</p>
        <p className="text-sm">{review.contractor_name} · Contract {review.contract_number} · {review.depot_name}</p>
        <p className="text-sm">Billing period: {review.period_from} to {review.period_to} · Bill date: {review.bill_date} · {review.total_bags} bags</p>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs border-collapse" aria-label="Approved workslip billing lines">
            <thead><tr className="bg-slate-100">
              <th className="p-2">Work / schedule item</th><th className="p-2">Quantity</th><th className="p-2">Rate</th><th className="p-2">Amount</th>
            </tr></thead>
            <tbody>{review.items.map((line) => <tr key={line.id} className="border-b">
              <td className="p-2">{line.description}{line.schedule_item_number && ` (${line.schedule_item_number})`}</td>
              <td className="p-2">{line.quantity} · {line.bags} bags / {line.weight_mt} MT</td>
              <td className="p-2">₹{line.rate} ({line.unit.replace(/_/g, " ").toLowerCase()})</td>
              <td className="p-2">₹{line.amount}</td>
            </tr>)}</tbody>
          </table>
        </div>
        <p className="text-sm">Gross ₹{review.gross_amount} · GST ({review.gst_percent}%) +₹{review.gst_amount}
          {" · "}TDS ({review.tds_percent}%) −₹{review.tds_amount} · <strong>Draft net ₹{review.net_payable_amount}</strong></p>
        <label className="flex items-start gap-2 text-sm">
          <input type="checkbox" className="mt-1" checked={confirmed} disabled={!!busy}
            onChange={(event) => setConfirmed(event.target.checked)} />
          I checked the photo against this approved workslip and reviewed the dates, quantities, rates and taxes.
        </label>
        <button type="button" className={button} disabled={!confirmed || !!busy} onClick={generate}>
          {busy === "save" ? "Creating draft…" : "Create draft bill"}
        </button>
      </div>}
      {notice && <p role="status" className="text-sm text-emerald-800">{notice}</p>}
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
    </section>
  );
}
