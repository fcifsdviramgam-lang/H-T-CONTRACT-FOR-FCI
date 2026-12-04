import React, { useEffect, useState } from "react";
import { apiFetch, downloadFile } from "../services/api";
import { MasterBundle } from "../types";
import { LabourExcelImport } from "../components/LabourExcelImport";

export const LabourManagementPage: React.FC<{ masters: MasterBundle }> = ({ masters }) => {
  const [gangs, setGangs] = useState<any[]>([]);
  const [labourers, setLabourers] = useState<any[]>([]);
  const [productivity, setProductivity] = useState<any[]>([]);
  const [gangCode, setGangCode] = useState("");
  const [gangName, setGangName] = useState("");
  const [contractorId, setContractorId] = useState("");
  const [labourCount, setLabourCount] = useState("12");
  const [labCode, setLabCode] = useState("");
  const [labName, setLabName] = useState("");
  const [labGangId, setLabGangId] = useState("");
  const [msg, setMsg] = useState("");
  const [loadError, setLoadError] = useState("");

  const load = async () => {
    const [g, l, p] = await Promise.all([
      apiFetch<any[]>("/api/v1/labour/gangs"),
      apiFetch<any[]>("/api/v1/labour/labourers"),
      apiFetch<any[]>("/api/v1/labour/productivity"),
    ]);
    setGangs(g);
    setLabourers(l);
    setProductivity(p);
    setLoadError("");
  };

  useEffect(() => {
    void load().catch((err) => setLoadError(err instanceof Error ? err.message : "Could not load labour details."));
  }, []);

  const createGang = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch("/api/v1/labour/gangs", {
      method: "POST",
      body: JSON.stringify({ gang_code: gangCode, gang_name: gangName, contractor_id: Number(contractorId), total_labour_count: Number(labourCount || 0) }),
    });
    setGangCode("");
    setGangName("");
    setMsg("Labour gang created.");
    load();
  };

  const createLabourer = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch("/api/v1/labour/labourers", {
      method: "POST",
      body: JSON.stringify({ labour_code: labCode, full_name: labName, contractor_id: Number(contractorId), current_gang_id: labGangId ? Number(labGangId) : undefined }),
    });
    setLabCode("");
    setLabName("");
    setMsg("Labourer registered.");
    load();
  };

  const bulkAttend = async (gid: number) => {
    const r = await apiFetch<any>("/api/v1/labour/attendance/bulk", {
      method: "POST",
      body: JSON.stringify({ attendance_date: new Date().toISOString().slice(0, 10), shift: "DAY", gang_id: gid, status: "PRESENT" }),
    });
    setMsg(`Marked ${r.marked_count} labourers PRESENT for gang.`);
  };

  return (
    <div className="space-y-5">
      {msg && <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-sm text-emerald-800">{msg}</div>}
      {loadError && <p role="alert" className="p-3 rounded-lg bg-red-50 border border-red-200 text-sm text-red-700">{loadError}</p>}
      <LabourExcelImport masters={masters} gangs={gangs} onImported={load} />
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <form onSubmit={createGang} className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
          <h3 className="text-sm font-bold text-slate-800">Create Labour Gang</h3>
          <div className="grid grid-cols-2 gap-2">
            <input required value={gangCode} onChange={(e) => setGangCode(e.target.value)} placeholder="Gang Code (e.g. G001)" className="h-10 px-3 rounded-lg border text-sm" />
            <input required value={gangName} onChange={(e) => setGangName(e.target.value)} placeholder="Gang Name" className="h-10 px-3 rounded-lg border text-sm" />
            <select required value={contractorId} onChange={(e) => setContractorId(e.target.value)} className="h-10 px-3 rounded-lg border text-sm bg-white">
              <option value="">Contractor</option>
              {masters.contractors.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
            <input type="number" min="0" value={labourCount} onChange={(e) => setLabourCount(e.target.value)} placeholder="Labour Count" className="h-10 px-3 rounded-lg border text-sm" />
          </div>
          <button type="submit" className="touch-btn bg-fci-700 text-white text-sm">Save Gang</button>
        </form>

        <form onSubmit={createLabourer} className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
          <h3 className="text-sm font-bold text-slate-800">Register Labourer</h3>
          <div className="grid grid-cols-2 gap-2">
            <input required value={labCode} onChange={(e) => setLabCode(e.target.value)} placeholder="Labour ID" className="h-10 px-3 rounded-lg border text-sm" />
            <input required value={labName} onChange={(e) => setLabName(e.target.value)} placeholder="Full Name" className="h-10 px-3 rounded-lg border text-sm" />
            <select required value={contractorId} onChange={(e) => setContractorId(e.target.value)} className="h-10 px-3 rounded-lg border text-sm bg-white">
              <option value="">Contractor</option>
              {masters.contractors.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
            <select value={labGangId} onChange={(e) => setLabGangId(e.target.value)} className="h-10 px-3 rounded-lg border text-sm bg-white">
              <option value="">Assign Gang</option>
              {gangs.map((g) => <option key={g.id} value={g.id}>{g.gang_code}</option>)}
            </select>
          </div>
          <button type="submit" className="touch-btn bg-slate-800 text-white text-sm">Register Labourer</button>
        </form>
      </div>

      <section aria-label="Registered labour details" className="bg-white rounded-xl border border-slate-200 p-4">
        <h3 className="text-sm font-bold text-slate-800 mb-3">Labour Register ({labourers.length})</h3>
        <div className="max-h-96 overflow-auto"><table aria-label="Labour register" className="w-full text-xs text-left border-collapse">
          <thead><tr className="bg-slate-100">{["Labour ID", "Full name", "Mobile", "Category", "Contractor", "Gang", "Joining date"].map((label) => <th className="p-2 border" key={label}>{label}</th>)}</tr></thead>
          <tbody>{labourers.length ? labourers.map((labourer) => <tr key={labourer.id}>
            <td className="p-2 border font-semibold">{labourer.labour_code}</td><td className="p-2 border">{labourer.full_name}</td><td className="p-2 border">{labourer.mobile_number || "—"}</td>
            <td className="p-2 border">{labourer.category}</td><td className="p-2 border">{masters.contractors.find((c) => c.id === labourer.contractor_id)?.name || "—"}</td>
            <td className="p-2 border">{gangs.find((g) => g.id === labourer.current_gang_id)?.gang_code || "Unassigned"}</td><td className="p-2 border">{labourer.joining_date || "—"}</td>
          </tr>) : <tr><td colSpan={7} className="p-3 border text-slate-500">No registered labourers yet.</td></tr>}</tbody>
        </table></div>
      </section>

      <div className="bg-white rounded-xl border border-slate-200 p-4">
        <h3 className="text-sm font-bold text-slate-800 mb-3">Labour Gangs &amp; Bulk Attendance ({gangs.length} Gangs, {labourers.length} Labourers)</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-xs border-collapse">
            <thead>
              <tr className="bg-slate-100 text-left">
                <th className="p-2 border">Gang Code</th>
                <th className="p-2 border">Name</th>
                <th className="p-2 border">Labour Count</th>
                <th className="p-2 border">Status</th>
                <th className="p-2 border">Quick Attendance</th>
              </tr>
            </thead>
            <tbody>
              {gangs.map((g) => (
                <tr key={g.id}>
                  <td className="p-2 border font-semibold">{g.gang_code}</td>
                  <td className="p-2 border">{g.gang_name}</td>
                  <td className="p-2 border">{g.total_labour_count}</td>
                  <td className="p-2 border">{g.availability_status}</td>
                  <td className="p-2 border">
                    <button onClick={() => bulkAttend(g.id)} className="px-2.5 py-1 rounded bg-emerald-600 text-white font-medium">Mark Gang Present</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 p-4">
        <h3 className="text-sm font-bold text-slate-800 mb-1">Gang Productivity Analytics</h3>
        <p className="text-xs text-slate-500 mb-3">Productivity metrics are for operational monitoring only and do not automatically determine statutory/contractual wages.</p>
        <div className="overflow-x-auto">
          <table className="w-full text-xs border-collapse">
            <thead>
              <tr className="bg-slate-100 text-left">
                <th className="p-2 border">Gang</th>
                <th className="p-2 border">Total Bags</th>
                <th className="p-2 border">Wagons</th>
                <th className="p-2 border">Trucks</th>
                <th className="p-2 border">Hours</th>
                <th className="p-2 border">Bags/Hr</th>
                <th className="p-2 border">Avg/Labourer</th>
              </tr>
            </thead>
            <tbody>
              {productivity.map((p) => (
                <tr key={p.gang_id}>
                  <td className="p-2 border font-semibold">{p.gang_code} — {p.gang_name}</td>
                  <td className="p-2 border">{p.total_bags_handled}</td>
                  <td className="p-2 border">{p.wagons_handled}</td>
                  <td className="p-2 border">{p.trucks_handled}</td>
                  <td className="p-2 border">{p.total_working_hours}</td>
                  <td className="p-2 border">{p.bags_per_hour}</td>
                  <td className="p-2 border">{p.avg_productivity_per_labourer}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

type TruckPreview = {
  imported: number;
  ready: number;
  invalid: number;
  rows: { row: number; status: "ready" | "invalid" | "duplicate"; registration_number?: string; detail?: string }[];
};

export const TruckManagementPage: React.FC<{ masters: MasterBundle; canImport: boolean }> = ({ masters, canImport }) => {
  const [truckFile, setTruckFile] = useState<File | null>(null);
  const [importContractor, setImportContractor] = useState("");
  const [preview, setPreview] = useState<TruckPreview | null>(null);
  const [importBusy, setImportBusy] = useState(false);
  const [trucks, setTrucks] = useState<any[]>([]);
  const [trips, setTrips] = useState<any[]>([]);
  const [ops, setOps] = useState<any[]>([]);
  const [recon, setRecon] = useState<any[]>([]);
  const [regNo, setRegNo] = useState("");
  const [driverName, setDriverName] = useState("");
  const [contractorId, setContractorId] = useState("");

  // Log Truck Trip form
  const [tripTruckId, setTripTruckId] = useState("");
  const [tripOpId, setTripOpId] = useState("");
  const [tripCommId, setTripCommId] = useState("");
  const [tripSource, setTripSource] = useState("Railway Siding");
  const [tripDest, setTripDest] = useState("Depot Godown");
  const [tripLoaded, setTripLoaded] = useState("");
  const [tripUnloaded, setTripUnloaded] = useState("0");
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const load = async () => {
    const [t, tr, rc, opList] = await Promise.all([
      apiFetch<any[]>("/api/v1/trucks"),
      apiFetch<any[]>("/api/v1/trucks/trips"),
      apiFetch<any[]>("/api/v1/trucks/reconciliation"),
      apiFetch<any[]>("/api/v1/operations"),
    ]);
    setTrucks(t);
    setTrips(tr);
    setRecon(rc);
    setOps(opList);
  };

  useEffect(() => {
    load();
  }, []);

  const registerTruck = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr("");
    try {
      await apiFetch("/api/v1/trucks", {
        method: "POST",
        body: JSON.stringify({ registration_number: regNo, driver_name: driverName, contractor_id: Number(contractorId) }),
      });
      setRegNo("");
      setDriverName("");
      setMsg("Truck registered.");
      load();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const importWorkbook = async (isPreview: boolean) => {
    if (!truckFile || !importContractor || importBusy) return;
    setErr("");
    setMsg("");
    setImportBusy(true);
    const form = new FormData();
    form.set("file", truckFile);
    form.set("contractor_id", importContractor);
    form.set("preview", String(isPreview));
    try {
      const result = await apiFetch<TruckPreview>("/api/v1/trucks/import-excel", { method: "POST", body: form });
      if (isPreview) setPreview(result);
      else {
        setPreview(null);
        setMsg(`Imported ${result.imported} truck(s). Existing records were not changed.`);
        await load();
      }
    } catch (error) {
      setPreview(null);
      setErr(error instanceof Error ? error.message : "Unable to import the workbook.");
    } finally {
      setImportBusy(false);
    }
  };

  const logTrip = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr("");
    try {
      const r = await apiFetch<any>("/api/v1/trucks/trips", {
        method: "POST",
        body: JSON.stringify({
          trip_date: new Date().toISOString().slice(0, 10),
          truck_id: Number(tripTruckId),
          operation_id: Number(tripOpId),
          commodity_id: Number(tripCommId),
          source_location: tripSource,
          destination_location: tripDest,
          bags_loaded: Number(tripLoaded || 0),
          bags_unloaded: Number(tripUnloaded || 0),
          status: Number(tripUnloaded || 0) >= Number(tripLoaded || 0) && Number(tripLoaded || 0) > 0 ? "TRIP_COMPLETED" : "IN_TRANSIT",
        }),
      });
      setTripLoaded("");
      setTripUnloaded("0");
      setMsg(`Logged trip ${r.trip_number}`);
      load();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const completeTrip = async (tr: any) => {
    await apiFetch(`/api/v1/trucks/trips/${tr.id}`, {
      method: "PATCH",
      body: JSON.stringify({ bags_unloaded: tr.bags_loaded, status: "TRIP_COMPLETED" }),
    });
    setMsg(`Trip ${tr.trip_number} marked completed.`);
    load();
  };

  return (
    <div className="space-y-5">
      {msg && <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-sm text-emerald-800">{msg}</div>}
      {err && <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-sm text-red-700">{err}</div>}
      {canImport && (
        <section aria-labelledby="truck-import-title" className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
          <h3 id="truck-import-title" className="text-sm font-bold text-slate-800">Import trucks from Excel</h3>
          <p className="text-sm text-slate-600">Preview up to 500 trucks for one contractor. Duplicate registrations are skipped; existing records are never updated.</p>
          <button type="button" className="text-sm font-semibold text-fci-700 underline" onClick={() => {
            downloadFile("/api/v1/trucks/import-template", "fci-truck-import.xlsx")
              .catch((error) => setErr(error instanceof Error ? error.message : "Template download failed."));
          }}>Download truck template</button>
          <div className="grid gap-2 sm:grid-cols-2">
            <label className="grid gap-1 text-sm text-slate-700">Contractor
              <select value={importContractor} disabled={importBusy} onChange={(e) => { setImportContractor(e.target.value); setPreview(null); }} className="h-10 px-2 rounded-lg border bg-white">
                <option value="">Select Contractor</option>
                {masters.contractors.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
            </label>
            <label className="grid gap-1 text-sm text-slate-700">Truck workbook (.xlsx)
              <input type="file" accept=".xlsx" disabled={importBusy} onChange={(e) => { setTruckFile(e.target.files?.[0] || null); setPreview(null); }} />
            </label>
          </div>
          <button type="button" className="touch-btn bg-slate-800 text-white text-sm disabled:opacity-50" disabled={!truckFile || !importContractor || importBusy} onClick={() => void importWorkbook(true)}>Preview import</button>
          {preview && (
            <div className="space-y-2">
              <p role="status" className="text-sm">{preview.ready} ready, {preview.invalid} invalid, {preview.rows.filter((row) => row.status === "duplicate").length} duplicates.</p>
              {preview.invalid > 0 && <p className="text-sm text-red-700">Correct the invalid rows and select the workbook again.</p>}
              {preview.rows.length > 0 && <ul className="max-h-60 overflow-auto border rounded divide-y text-sm" aria-label="Import preview rows">
                {preview.rows.map((row) => <li className="p-2" key={row.row}>Row {row.row}: {row.registration_number || ""} {row.status}{row.detail ? ` — ${row.detail}` : ""}</li>)}
              </ul>}
              <button type="button" className="touch-btn bg-fci-700 text-white text-sm disabled:opacity-50" disabled={!preview.ready || !!preview.invalid || importBusy} onClick={() => void importWorkbook(false)}>Import {preview.ready} trucks</button>
            </div>
          )}
        </section>
      )}
      <form onSubmit={registerTruck} className="bg-white rounded-xl border border-slate-200 p-4 flex flex-wrap gap-3 items-end">
        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">Registration Number</label>
          <input required value={regNo} onChange={(e) => setRegNo(e.target.value)} placeholder="GJ02XX1234" className="h-10 px-3 rounded-lg border text-sm" />
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">Driver Name</label>
          <input value={driverName} onChange={(e) => setDriverName(e.target.value)} placeholder="Driver Name" className="h-10 px-3 rounded-lg border text-sm" />
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">Contractor</label>
          <select required value={contractorId} onChange={(e) => setContractorId(e.target.value)} className="h-10 px-3 rounded-lg border text-sm bg-white">
            <option value="">Select Contractor</option>
            {masters.contractors.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </div>
        <button type="submit" className="touch-btn bg-fci-700 text-white text-sm">Register Truck</button>
      </form>

      <form onSubmit={logTrip} className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
        <h3 className="text-sm font-bold text-slate-800">Log Truck Trip</h3>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2">
          <select required value={tripTruckId} onChange={(e) => setTripTruckId(e.target.value)} className="h-10 px-2 rounded-lg border text-sm bg-white">
            <option value="">Select Truck</option>
            {trucks.map((t) => <option key={t.id} value={t.id}>{t.registration_number} ({t.status})</option>)}
          </select>
          <select required value={tripOpId} onChange={(e) => setTripOpId(e.target.value)} className="h-10 px-2 rounded-lg border text-sm bg-white">
            <option value="">Select Operation</option>
            {ops.map((o) => <option key={o.id} value={o.id}>{o.operation_number} ({o.operation_kind})</option>)}
          </select>
          <select required value={tripCommId} onChange={(e) => setTripCommId(e.target.value)} className="h-10 px-2 rounded-lg border text-sm bg-white">
            <option value="">Select Commodity</option>
            {masters.commodities.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
          <input required type="number" inputMode="numeric" min="0" value={tripLoaded} onChange={(e) => setTripLoaded(e.target.value)} placeholder="Bags Loaded" className="h-10 px-3 rounded-lg border text-sm" />
          <input value={tripSource} onChange={(e) => setTripSource(e.target.value)} placeholder="Source" className="h-10 px-3 rounded-lg border text-sm" />
          <input value={tripDest} onChange={(e) => setTripDest(e.target.value)} placeholder="Destination" className="h-10 px-3 rounded-lg border text-sm" />
          <input type="number" inputMode="numeric" min="0" value={tripUnloaded} onChange={(e) => setTripUnloaded(e.target.value)} placeholder="Bags Unloaded" className="h-10 px-3 rounded-lg border text-sm" />
          <button type="submit" className="touch-btn bg-slate-800 text-white text-sm">Save Trip</button>
        </div>
      </form>

      <div className="bg-white rounded-xl border border-slate-200 p-4">
        <h3 className="text-sm font-bold text-slate-800 mb-2">Truck Trips ({trips.length})</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-xs border-collapse">
            <thead>
              <tr className="bg-slate-100 text-left">
                <th className="p-2 border">Trip No</th>
                <th className="p-2 border">Truck</th>
                <th className="p-2 border">Route</th>
                <th className="p-2 border">Loaded / Unloaded</th>
                <th className="p-2 border">Status</th>
                <th className="p-2 border">Action</th>
              </tr>
            </thead>
            <tbody>
              {trips.map((tr) => (
                <tr key={tr.id}>
                  <td className="p-2 border font-semibold">{tr.trip_number}</td>
                  <td className="p-2 border">{tr.truck_number}</td>
                  <td className="p-2 border">{tr.source_location} → {tr.destination_location}</td>
                  <td className="p-2 border">{tr.bags_loaded} / {tr.bags_unloaded}</td>
                  <td className="p-2 border">{tr.status}</td>
                  <td className="p-2 border">
                    {tr.status !== "TRIP_COMPLETED" && (
                      <button onClick={() => completeTrip(tr)} className="px-2 py-1 rounded bg-emerald-700 text-white">Complete Trip</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 p-4">
        <h3 className="text-sm font-bold text-slate-800 mb-2">Truck &amp; Wagon Reconciliation</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-xs border-collapse">
            <thead>
              <tr className="bg-slate-100 text-left">
                <th className="p-2 border">Wagon</th>
                <th className="p-2 border">Expected</th>
                <th className="p-2 border">Actual Physical</th>
                <th className="p-2 border">Truck Trips</th>
                <th className="p-2 border">Truck Loaded</th>
                <th className="p-2 border">Discrepancy</th>
              </tr>
            </thead>
            <tbody>
              {recon.map((r) => (
                <tr key={r.wagon_id}>
                  <td className="p-2 border font-semibold">{r.wagon_number}</td>
                  <td className="p-2 border">{r.expected_bags}</td>
                  <td className="p-2 border">{r.actual_physical_bags}</td>
                  <td className="p-2 border">{r.total_truck_trips}</td>
                  <td className="p-2 border">{r.total_truck_loaded_bags}</td>
                  <td className={`p-2 border font-semibold ${r.wagon_vs_truck_discrepancy !== 0 ? "text-red-600" : "text-emerald-700"}`}>
                    {r.wagon_vs_truck_discrepancy}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
