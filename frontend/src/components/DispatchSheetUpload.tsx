import { useRef, useState } from "react";
import { apiFetch, downloadFile } from "../services/api";

export type DispatchPreview = {
  ready: number; invalid: number; total_bags: number; total_weight_mt: string;
  source_sheet?: string; source_format?: string; weight_basis?: string; source_weight_unit?: string;
  original_bags?: number; made_up_bags?: number; uses_saved_formula_values?: boolean;
  rows: Array<{ row: number; status: "ready" | "invalid"; wagon_number?: string;
    expected_bags?: number; expected_weight_mt?: string; original_bags?: number; made_up_bags?: number; detail?: string }>;
};
export type DispatchSheet = { file: File; preview: DispatchPreview | null };

export function DispatchSheetUpload({ value, onChange, disabled }: {
  value: DispatchSheet | null; onChange: (sheet: DispatchSheet | null) => void; disabled: boolean;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const fileInput = useRef<HTMLInputElement>(null);
  async function preview() {
    if (!value || busy || disabled) return;
    setBusy(true);
    setError("");
    onChange({ file: value.file, preview: null });
    const body = new FormData();
    body.set("file", value.file);
    try {
      const result = await apiFetch<DispatchPreview>("/api/v1/operations/dispatch-sheet/preview", { method: "POST", body });
      onChange({ file: value.file, preview: result });
    } catch (err) {
      onChange({ file: value.file, preview: null });
      setError(err instanceof Error ? err.message : "Could not read the dispatch sheet.");
    } finally { setBusy(false); }
  }
  return <section aria-label="Receipt dispatch sheet" className="border rounded-lg p-3 space-y-3">
    <div className="flex flex-wrap justify-between gap-2">
      <h3 className="text-sm font-semibold">Upload dispatch sheet (optional)</h3>
      <button type="button" className="text-sm text-fci-700 underline" disabled={disabled || busy}
        onClick={() => void downloadFile("/api/v1/operations/dispatch-sheet/template", "fci-dispatch-sheet.xlsx")
          .catch((err) => setError(err instanceof Error ? err.message : "Download failed."))}>Download dispatch template</button>
    </div>
    <p className="text-sm text-slate-600">Upload Excel (.xlsx), up to 500 wagons and 1 MB. FCI dispatch workbooks with a cover letter, consolidated wagon statement and ICCS reports are detected automatically. The wagon statement supplies original plus made-up bags and net weight, converted to MT.</p>
    <p className="text-xs text-slate-600">For a simple sheet, use Wagon Number, Bags and Weight MT (or Weight KG) in the first tab. Paste formula results as values in simple sheets. For FCI statements, recalculate and save the original workbook in Excel before uploading.</p>
    <label className="block text-sm">Dispatch sheet
      <input ref={fileInput} type="file" accept=".xlsx" disabled={busy || disabled} className="block max-w-full" onChange={(e) => {
        const file = e.target.files?.[0];
        onChange(file ? { file, preview: null } : null);
        setError("");
      }} />
    </label>
    {value && <div className="flex flex-wrap gap-2">
      <button type="button" disabled={busy || disabled} className="touch-btn text-sm bg-slate-800 text-white disabled:opacity-50" onClick={() => void preview()}>
        {busy ? "Reading dispatch sheet…" : "Preview dispatch sheet"}
      </button>
      <button type="button" disabled={busy || disabled} className="touch-btn text-sm border" onClick={() => {
        onChange(null); setError(""); if (fileInput.current) fileInput.current.value = "";
      }}>Remove sheet</button>
    </div>}
    {value?.preview && <div className="space-y-2">
      <p role="status" className="text-sm font-medium">{value.preview.ready} ready wagons · {value.preview.total_bags} bags · {value.preview.total_weight_mt} MT · {value.preview.invalid} invalid rows</p>
      {value.preview.source_sheet && <p className="text-sm text-slate-600">Source: {value.preview.source_sheet} · {value.preview.source_format}
        {value.preview.weight_basis && ` · ${value.preview.weight_basis} (${value.preview.source_weight_unit} converted to MT)`}
      </p>}
      {value.preview.original_bags != null && <p className="text-sm text-slate-600">{value.preview.original_bags} original bags + {value.preview.made_up_bags ?? 0} made-up bags.</p>}
      {value.preview.uses_saved_formula_values && <p className="text-xs text-slate-600">Using the workbook’s saved calculated values. Check the preview against the dispatch documents before creating the receipt.</p>}
      <div className="max-h-64 overflow-auto">
        <table className="w-full text-sm text-left border-collapse" aria-label="Dispatch sheet preview">
          <thead><tr><th className="p-2 border">Row</th><th className="p-2 border">Wagon</th><th className="p-2 border">Bags (including made-up)</th><th className="p-2 border">Weight (MT)</th><th className="p-2 border">Status</th></tr></thead>
          <tbody>{value.preview.rows.map((row) => <tr key={row.row}>
            <td className="p-2 border">{row.row}</td><td className="p-2 border">{row.wagon_number || "—"}</td>
            <td className="p-2 border">{row.expected_bags ?? "—"}{row.made_up_bags != null && <span className="block text-xs text-slate-500">{row.original_bags} original + {row.made_up_bags} made-up</span>}</td><td className="p-2 border">{row.expected_weight_mt ?? "—"}</td>
            <td className="p-2 border">{row.detail || row.status}</td>
          </tr>)}</tbody>
        </table>
      </div>
      <p className="text-xs text-slate-600">{value.preview.invalid ? "Correct invalid rows and upload again before creating the receipt."
        : "Create the receipt to save these wagons and use the sheet totals. Then select a wagon when assigning a gang or truck."}</p>
    </div>}
    {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
  </section>;
}
