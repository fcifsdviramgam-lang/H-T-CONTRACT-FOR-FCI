import React, { useEffect, useState } from "react";
import { apiFetch } from "../services/api";
import { MasterBundle } from "../types";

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

  const load = async () => {
    const [g, l, p] = await Promise.all([
      apiFetch<any[]>("/api/v1/labour/gangs"),
      apiFetch<any[]>("/api/v1/labour/labourers"),
      apiFetch<any[]>("/api/v1/labour/productivity"),
    ]);
    setGangs(g);
    setLabourers(l);
    setProductivity(p);
  };

  useEffect(() => {
    load();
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

export const TruckManagementPage: React.FC<{ masters: MasterBundle }> = ({ masters }) => {
  const [trucks, setTrucks] = useState<any[]>([]);
  const [trips, setTrips] = useState<any[]>([]);
  const [recon, setRecon] = useState<any[]>([]);
  const [regNo, setRegNo] = useState("");
  const [driverName, setDriverName] = useState("");
  const [contractorId, setContractorId] = useState("");
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const load = async () => {
    const [t, tr, rc] = await Promise.all([
      apiFetch<any[]>("/api/v1/trucks"),
      apiFetch<any[]>("/api/v1/trucks/trips"),
      apiFetch<any[]>("/api/v1/trucks/reconciliation"),
    ]);
    setTrucks(t);
    setTrips(tr);
    setRecon(rc);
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

  return (
    <div className="space-y-5">
      {msg && <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-sm text-emerald-800">{msg}</div>}
      {err && <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-sm text-red-700">{err}</div>}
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

      <div className="bg-white rounded-xl border border-slate-200 p-4">
        <h3 className="text-sm font-bold text-slate-800 mb-2">Registered Trucks ({trucks.length}) &amp; Trips ({trips.length})</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-xs border-collapse">
            <thead>
              <tr className="bg-slate-100 text-left">
                <th className="p-2 border">Truck No</th>
                <th className="p-2 border">Driver</th>
                <th className="p-2 border">Status</th>
              </tr>
            </thead>
            <tbody>
              {trucks.map((t) => (
                <tr key={t.id}>
                  <td className="p-2 border font-semibold">{t.registration_number}</td>
                  <td className="p-2 border">{t.driver_name || "-"}</td>
                  <td className="p-2 border">{t.status}</td>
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
