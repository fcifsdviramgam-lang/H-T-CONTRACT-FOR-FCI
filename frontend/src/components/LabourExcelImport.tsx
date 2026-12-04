import { useEffect, useRef, useState } from "react";
import { apiFetch, downloadFile } from "../services/api";
import type { MasterBundle } from "../types";

type Gang = { id: number; gang_code: string; gang_name: string; contractor_id: number; availability_status: string;
  assigned_depot_id?: number | null; assigned_siding_id?: number | null };
type Preview = { ready: number; invalid: number; imported: number; rows: Array<{
  row: number; status: "ready" | "invalid" | "duplicate"; labour_code?: string; full_name?: string;
  mobile_number?: string | null; category?: string; joining_date?: string | null; gang_code?: string | null; detail?: string;
}> };
const field = "block w-full h-10 px-3 rounded-lg border border-slate-300 bg-white text-sm";

export function LabourExcelImport({ masters, gangs, onImported }: {
  masters: MasterBundle; gangs: Gang[]; onImported: () => Promise<void>;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [contractor, setContractor] = useState("");
  const [gang, setGang] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const inFlight = useRef(false);
  const mounted = useRef(true);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  const gangOptions = gangs.filter((g) => String(g.contractor_id) === contractor && g.availability_status !== "INACTIVE"
    && (g.assigned_depot_id != null ? masters.depots.some((d) => d.id === g.assigned_depot_id)
      : g.assigned_siding_id != null ? masters.sidings.some((s) => s.id === g.assigned_siding_id) : true));
  function invalidate() { setPreview(null); setError(""); setNotice(""); }

  async function upload(dryRun: boolean) {
    if (!file || !contractor || inFlight.current || (!dryRun && (!preview?.ready || preview.invalid))) return;
    inFlight.current = true; setBusy(true); setError(""); setNotice("");
    if (dryRun) setPreview(null);
    const body = new FormData();
    body.set("file", file); body.set("contractor_id", contractor); body.set("preview", String(dryRun));
    if (gang) body.set("gang_id", gang);
    try {
      const result = await apiFetch<Preview>("/api/v1/labour/labourers/import-excel", { method: "POST", body });
      if (!mounted.current) return;
      if (dryRun) setPreview(result);
      else {
        setPreview(null);
        setNotice(`Imported ${result.imported} labourer${result.imported === 1 ? "" : "s"}. Existing records were unchanged.`);
        try { await onImported(); }
        catch { if (mounted.current) setError("Import saved. Refresh Labour Management to see the updated labour register and gang counts."); }
      }
    } catch (err) {
      if (mounted.current) { setPreview(null); setError(err instanceof Error ? err.message : "Could not read the labour workbook."); }
    } finally { inFlight.current = false; if (mounted.current) setBusy(false); }
  }

  return <section aria-label="Labour details Excel upload" className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
    <div className="flex flex-wrap items-baseline justify-between gap-2">
      <h3 className="text-sm font-bold text-slate-800">Upload labour details from Excel</h3>
      <button type="button" disabled={busy} className="text-sm font-semibold text-fci-700 underline" onClick={() => {
        downloadFile("/api/v1/labour/labourers/import-template", "fci-labour-import.xlsx")
          .catch((err) => setError(err instanceof Error ? err.message : "Template download failed."));
      }}>Download labour template</button>
    </div>
    <p className="text-sm text-slate-600">Labour ID and Full Name are required. Mobile Number, Category, Joining Date, Gang Code and Remarks are optional. Upload the first worksheet, up to 500 labourers and 1 MB (.xlsx).</p>
    <p className="text-xs text-slate-500">Select one contractor for the file. A row’s Gang Code takes priority over the default gang below. Keep IDs and mobile numbers as Excel text; use YYYY-MM-DD or DD/MM/YYYY for dates and paste formulas as values.</p>
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      <label className="text-sm font-medium">Contractor
        <select aria-label="Import labour contractor" className={field} disabled={busy} value={contractor} onChange={(e) => { setContractor(e.target.value); setGang(""); invalidate(); }}>
          <option value="">Select contractor</option>{masters.contractors.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
      </label>
      <label className="text-sm font-medium">Default gang (optional)
        <select aria-label="Default labour gang" className={field} disabled={busy || !contractor} value={gang} onChange={(e) => { setGang(e.target.value); invalidate(); }}>
          <option value="">Use sheet gang code or leave unassigned</option>{gangOptions.map((g) => <option key={g.id} value={g.id}>{g.gang_code} – {g.gang_name}</option>)}
        </select>
      </label>
      <label className="text-sm font-medium">Labour workbook (.xlsx)
        <input type="file" accept=".xlsx" className="block max-w-full mt-2 text-sm" disabled={busy} onChange={(e) => { setFile(e.target.files?.[0] || null); invalidate(); }} />
      </label>
    </div>
    <button type="button" disabled={busy || !file || !contractor} className="touch-btn bg-slate-800 text-white text-sm disabled:opacity-50" onClick={() => void upload(true)}>
      {busy ? "Processing…" : "Preview Labour Sheet"}
    </button>
    {preview && <div className="space-y-2">
      <p role="status" className="text-sm">{preview.ready} ready, {preview.invalid} invalid, {preview.rows.filter((r) => r.status === "duplicate").length} duplicates.</p>
      {!!preview.invalid && <p className="text-sm text-red-700">Correct invalid rows, select the updated workbook and preview it again.</p>}
      <div className="max-h-72 overflow-auto"><table aria-label="Labour import preview" className="w-full text-xs text-left border-collapse">
        <thead><tr className="bg-slate-100">{["Row", "Labour ID", "Full name", "Mobile", "Category", "Joining date", "Gang", "Status"].map((label) => <th className="p-2 border" key={label}>{label}</th>)}</tr></thead>
        <tbody>{preview.rows.map((row) => <tr key={row.row}>
          <td className="p-2 border">{row.row}</td><td className="p-2 border">{row.labour_code || "—"}</td><td className="p-2 border">{row.full_name || "—"}</td>
          <td className="p-2 border">{row.mobile_number || "—"}</td><td className="p-2 border">{row.category || "—"}</td>
          <td className="p-2 border">{row.joining_date || "—"}</td><td className="p-2 border">{row.gang_code || "Unassigned"}</td><td className="p-2 border">{row.detail || row.status}</td>
        </tr>)}</tbody>
      </table></div>
      <button type="button" disabled={busy || !preview.ready || !!preview.invalid} className="touch-btn bg-fci-700 text-white text-sm disabled:opacity-50" onClick={() => void upload(false)}>Import {preview.ready} Labourer{preview.ready === 1 ? "" : "s"}</button>
    </div>}
    {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
    {notice && <p role="status" className="text-sm text-emerald-800">{notice}</p>}
  </section>;
}
