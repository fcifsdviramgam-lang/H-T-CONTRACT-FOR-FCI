import { useEffect, useRef, useState } from "react";
import { apiFetch, downloadFile } from "../services/api";

type Row = { row: number; status: "ready" | "duplicate" | "invalid"; wagon_number?: string; detail?: string };
type Preview = { ready: number; invalid: number; imported: number; rows: Row[] };

export function WagonExcelImport({ operationId, locked, onImported }: {
  operationId: number; locked: boolean; onImported: () => Promise<void>;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const mounted = useRef(true);
  const inFlight = useRef(false);
  const path = `/api/v1/operations/${operationId}/wagons`;
  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);

  async function upload(dryRun: boolean) {
    if (!file || locked || inFlight.current || (!dryRun && (!preview?.ready || preview.invalid))) return;
    inFlight.current = true;
    setBusy(true);
    setError("");
    setNotice("");
    const body = new FormData();
    body.set("file", file);
    body.set("preview", String(dryRun));
    try {
      const result = await apiFetch<Preview>(`${path}/import-excel`, { method: "POST", body });
      if (!mounted.current) return;
      if (dryRun) setPreview(result);
      else {
        setPreview(null);
        setNotice(`Imported ${result.imported} wagon(s). Existing wagons were unchanged.`);
        try { await onImported(); } catch { setError("Import saved. Reopen the operation to refresh the wagon list."); }
      }
    } catch (err) {
      if (mounted.current) {
        setPreview(null);
        setError(err instanceof Error ? err.message : "Could not read the wagon workbook.");
      }
    } finally {
      inFlight.current = false;
      if (mounted.current) setBusy(false);
    }
  }

  return (
    <section aria-label="Wagon Excel import" className="rounded-lg border border-slate-200 p-3 space-y-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h5 className="font-semibold text-sm text-slate-800">Import wagons from Excel</h5>
        <button type="button" className="text-sm font-medium text-fci-700 underline" onClick={() => {
          downloadFile(`${path}/import-template`, "fci-wagon-import.xlsx")
            .catch((err) => setError(err instanceof Error ? err.message : "Template download failed."));
        }}>Download wagon template</button>
      </div>
      {locked ? <p className="text-sm text-slate-600">This operation is locked. Upload is unavailable.</p> : <>
        <p className="text-sm text-slate-600">Use one .xlsx sheet for this operation, up to 500 rows. Preview before saving; duplicates never overwrite wagons.</p>
        <label className="block text-sm text-slate-700">
          Wagon workbook
          <input className="block max-w-full" type="file" accept=".xlsx" disabled={busy} onChange={(e) => {
            setFile(e.target.files?.[0] || null); setPreview(null); setError(""); setNotice("");
          }} />
        </label>
        <button type="button" className="touch-btn bg-slate-800 text-white text-sm disabled:opacity-50" disabled={!file || busy}
          onClick={() => void upload(true)}>Preview wagons</button>
        {preview && <div className="space-y-2">
          <p role="status" className="text-sm">{preview.ready} ready, {preview.invalid} invalid, {preview.rows.filter((row) => row.status === "duplicate").length} duplicates.</p>
          <ul aria-label="Wagon preview rows" className="max-h-52 overflow-auto border rounded divide-y text-sm">
            {preview.rows.map((row) => <li className="px-2 py-1.5" key={row.row}>
              Row {row.row}: {row.wagon_number ? `${row.wagon_number}: ` : ""}{row.status}{row.detail ? `. ${row.detail}` : ""}
            </li>)}
          </ul>
          <button type="button" className="touch-btn bg-fci-700 text-white text-sm disabled:opacity-50"
            disabled={busy || !preview.ready || !!preview.invalid} onClick={() => void upload(false)}>Import {preview.ready} wagons</button>
        </div>}
      </>}
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      {notice && <p role="status" className="text-sm text-emerald-800">{notice}</p>}
    </section>
  );
}
