import React, { useEffect, useState } from "react";
import { Download, Printer } from "lucide-react";
import { apiFetch, downloadFile } from "../services/api";
import { MasterBundle } from "../types";

export const UserManagementPage: React.FC<{ masters: MasterBundle }> = ({ masters }) => {
  const [users, setUsers] = useState<any[]>([]);
  const [username, setUsername] = useState("");
  const [fullName, setFullName] = useState("");
  const [tempPass, setTempPass] = useState("");
  const [roleCode, setRoleCode] = useState("FIELD_USER");
  const [depotId, setDepotId] = useState("");
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const load = async () => setUsers(await apiFetch<any[]>("/api/v1/users"));
  useEffect(() => {
    load();
  }, []);

  const createUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr("");
    try {
      await apiFetch("/api/v1/users", {
        method: "POST",
        body: JSON.stringify({
          username,
          full_name: fullName,
          temporary_password: tempPass,
          role_code: roleCode,
          locations: depotId ? [{ depot_id: Number(depotId) }] : [],
        }),
      });
      setUsername("");
      setFullName("");
      setTempPass("");
      setMsg("User account created.");
      load();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const toggleStatus = async (u: any) => {
    const next = u.status === "ACTIVE" ? "SUSPENDED" : "ACTIVE";
    await apiFetch(`/api/v1/users/${u.id}`, { method: "PATCH", body: JSON.stringify({ status: next }) });
    load();
  };

  return (
    <div className="space-y-5">
      {msg && <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-sm text-emerald-800">{msg}</div>}
      {err && <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-sm text-red-700">{err}</div>}
      <form onSubmit={createUser} className="bg-white rounded-xl border border-slate-200 p-4 grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-6 gap-2">
        <input required value={username} onChange={(e) => setUsername(e.target.value)} placeholder="Username" className="h-10 px-3 rounded-lg border text-sm" />
        <input required value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Full Name" className="h-10 px-3 rounded-lg border text-sm" />
        <input required type="password" value={tempPass} onChange={(e) => setTempPass(e.target.value)} placeholder="Temp Password (8+ chars)" className="h-10 px-3 rounded-lg border text-sm" />
        <select value={roleCode} onChange={(e) => setRoleCode(e.target.value)} className="h-10 px-2 rounded-lg border text-sm bg-white">
          <option value="FIELD_USER">Field User</option>
          <option value="ADMIN">Administrator</option>
        </select>
        <select value={depotId} onChange={(e) => setDepotId(e.target.value)} className="h-10 px-2 rounded-lg border text-sm bg-white">
          <option value="">Assigned Depot</option>
          {masters.depots.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
        </select>
        <button type="submit" className="h-10 rounded-lg bg-fci-700 text-white text-sm font-medium">Create User</button>
      </form>

      <div className="bg-white rounded-xl border border-slate-200 p-4 overflow-x-auto">
        <table className="w-full text-xs border-collapse">
          <thead>
            <tr className="bg-slate-100 text-left">
              <th className="p-2 border">Username</th>
              <th className="p-2 border">Name</th>
              <th className="p-2 border">Role</th>
              <th className="p-2 border">Status</th>
              <th className="p-2 border">Action</th>
            </tr>
          </thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.id}>
                <td className="p-2 border font-semibold">{u.username}</td>
                <td className="p-2 border">{u.full_name}</td>
                <td className="p-2 border">{u.role}</td>
                <td className="p-2 border">{u.status}</td>
                <td className="p-2 border">
                  <button onClick={() => toggleStatus(u)} className="px-2.5 py-1 rounded bg-slate-800 text-white">
                    {u.status === "ACTIVE" ? "Suspend" : "Activate"}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};

export const ReportsMISPage: React.FC = () => {
  const [reportType, setReportType] = useState("daily_receipt");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [search, setSearch] = useState("");
  const [data, setData] = useState<any | null>(null);

  const load = async () => {
    const qs = new URLSearchParams();
    if (dateFrom) qs.set("date_from", dateFrom);
    if (dateTo) qs.set("date_to", dateTo);
    if (search) qs.set("search", search);
    setData(await apiFetch(`/api/v1/reports/${reportType}?${qs.toString()}`));
  };

  useEffect(() => {
    load();
  }, [reportType]);

  const reportOptions = [
    ["daily_receipt", "Daily Receipt Report"],
    ["daily_issue", "Daily Issue Report"],
    ["wagon_handling", "Wagon-Wise Handling Report"],
    ["pending_wagons", "Pending Wagon Report"],
    ["quantity_discrepancy", "Quantity Discrepancy Report"],
    ["truck_movement", "Truck-Wise Movement Report"],
    ["pending_truck_trips", "Pending Truck Trip Report"],
    ["activity_handling", "Activity-Wise Bag Handling Report"],
    ["labour_attendance", "Daily Labour Attendance Report"],
    ["workslip_register", "Workslip Register"],
    ["approved_workslips", "Approved Workslip Report"],
    ["unbilled_workslips", "Unbilled Workslip Report"],
    ["bill_register", "Contractor Bill Register"],
    ["payment_status", "Payment Status Report"],
  ];

  return (
    <div className="space-y-4">
      <div className="no-print bg-white rounded-xl border border-slate-200 p-4 flex flex-wrap gap-2 items-end">
        <select value={reportType} onChange={(e) => setReportType(e.target.value)} className="h-10 px-3 rounded-lg border text-sm bg-white">
          {reportOptions.map(([k, lbl]) => <option key={k} value={k}>{lbl}</option>)}
        </select>
        <input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} className="h-10 px-2 rounded-lg border text-sm" />
        <input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} className="h-10 px-2 rounded-lg border text-sm" />
        <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search..." className="h-10 px-3 rounded-lg border text-sm" />
        <button onClick={load} className="h-10 px-4 rounded-lg bg-fci-700 text-white text-sm font-medium">Run</button>
        <button onClick={() => downloadFile(`/api/v1/reports/${reportType}/export/pdf`, `${reportType}.pdf`)} className="h-10 px-3 rounded-lg bg-slate-800 text-white text-xs inline-flex items-center gap-1">
          <Download className="w-3.5 h-3.5" /> PDF
        </button>
        <button onClick={() => downloadFile(`/api/v1/reports/${reportType}/export/excel`, `${reportType}.xlsx`)} className="h-10 px-3 rounded-lg bg-slate-200 text-slate-800 text-xs font-medium">Excel</button>
        <button onClick={() => window.print()} className="h-10 px-3 rounded-lg border text-xs inline-flex items-center gap-1">
          <Printer className="w-3.5 h-3.5" /> Print A4
        </button>
      </div>

      {data && (
        <div className="bg-white rounded-xl border border-slate-200 p-4 overflow-x-auto">
          <h3 className="text-base font-bold text-slate-900 mb-3">{data.title} ({data.total_count} records)</h3>
          <table className="w-full text-xs border-collapse">
            <thead>
              <tr className="bg-slate-100 text-left">
                {data.headers.map((h: string) => <th key={h} className="p-2 border">{h}</th>)}
              </tr>
            </thead>
            <tbody>
              {data.rows.map((r: any[], idx: number) => (
                <tr key={idx}>
                  {r.map((c: any, j: number) => <td key={j} className="p-2 border">{String(c ?? "-")}</td>)}
                </tr>
              ))}
              {data.totals && (
                <tr className="bg-slate-100 font-bold">
                  {data.totals.map((c: any, j: number) => <td key={j} className="p-2 border">{String(c ?? "")}</td>)}
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};

export const AuditTrailPage: React.FC = () => {
  const [logs, setLogs] = useState<any[]>([]);
  useEffect(() => {
    apiFetch<any[]>("/api/v1/audit").then(setLogs);
  }, []);
  return (
    <div className="bg-white rounded-xl border border-slate-200 p-4 overflow-x-auto">
      <h3 className="text-sm font-bold text-slate-800 mb-3">Immutable Audit Trail ({logs.length} recent events)</h3>
      <table className="w-full text-xs border-collapse">
        <thead>
          <tr className="bg-slate-100 text-left">
            <th className="p-2 border">Timestamp (UTC)</th>
            <th className="p-2 border">User</th>
            <th className="p-2 border">Action</th>
            <th className="p-2 border">Entity</th>
            <th className="p-2 border">Reason</th>
            <th className="p-2 border">IP</th>
          </tr>
        </thead>
        <tbody>
          {logs.map((l) => (
            <tr key={l.id}>
              <td className="p-2 border font-mono">{l.created_at}</td>
              <td className="p-2 border font-semibold">{l.username}</td>
              <td className="p-2 border">{l.action}</td>
              <td className="p-2 border">{l.entity_type} #{l.entity_id}</td>
              <td className="p-2 border">{l.reason || "-"}</td>
              <td className="p-2 border">{l.ip_address || "-"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};

export const SettingsPage: React.FC<{ masters: MasterBundle; onRefreshMasters: () => void }> = ({ masters, onRefreshMasters }) => {
  const [depotCode, setDepotCode] = useState("");
  const [depotName, setDepotName] = useState("");
  const [ctrCode, setCtrCode] = useState("");
  const [ctrName, setCtrName] = useState("");
  const [commCode, setCommCode] = useState("");
  const [commName, setCommName] = useState("");
  const [msg, setMsg] = useState("");

  const addDepot = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch("/api/v1/masters/depots", { method: "POST", body: JSON.stringify({ code: depotCode, name: depotName }) });
    setDepotCode("");
    setDepotName("");
    setMsg("Depot added.");
    onRefreshMasters();
  };

  const addContractor = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch("/api/v1/masters/contractors", { method: "POST", body: JSON.stringify({ code: ctrCode, name: ctrName }) });
    setCtrCode("");
    setCtrName("");
    setMsg("Contractor added.");
    onRefreshMasters();
  };

  const addCommodity = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch("/api/v1/masters/commodities", { method: "POST", body: JSON.stringify({ code: commCode, name: commName }) });
    setCommCode("");
    setCommName("");
    setMsg("Commodity added.");
    onRefreshMasters();
  };

  return (
    <div className="space-y-5">
      {msg && <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-sm text-emerald-800">{msg}</div>}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <form onSubmit={addDepot} className="bg-white rounded-xl border border-slate-200 p-4 space-y-2">
          <h4 className="text-sm font-bold">Add Depot ({masters.depots.length})</h4>
          <input required value={depotCode} onChange={(e) => setDepotCode(e.target.value)} placeholder="Depot Code" className="w-full h-10 px-3 rounded-lg border text-sm" />
          <input required value={depotName} onChange={(e) => setDepotName(e.target.value)} placeholder="Depot Name" className="w-full h-10 px-3 rounded-lg border text-sm" />
          <button type="submit" className="touch-btn w-full bg-fci-700 text-white text-sm">Save Depot</button>
        </form>
        <form onSubmit={addContractor} className="bg-white rounded-xl border border-slate-200 p-4 space-y-2">
          <h4 className="text-sm font-bold">Add Contractor ({masters.contractors.length})</h4>
          <input required value={ctrCode} onChange={(e) => setCtrCode(e.target.value)} placeholder="Contractor Code" className="w-full h-10 px-3 rounded-lg border text-sm" />
          <input required value={ctrName} onChange={(e) => setCtrName(e.target.value)} placeholder="Contractor Name" className="w-full h-10 px-3 rounded-lg border text-sm" />
          <button type="submit" className="touch-btn w-full bg-fci-700 text-white text-sm">Save Contractor</button>
        </form>
        <form onSubmit={addCommodity} className="bg-white rounded-xl border border-slate-200 p-4 space-y-2">
          <h4 className="text-sm font-bold">Add Commodity ({masters.commodities.length})</h4>
          <input required value={commCode} onChange={(e) => setCommCode(e.target.value)} placeholder="Commodity Code" className="w-full h-10 px-3 rounded-lg border text-sm" />
          <input required value={commName} onChange={(e) => setCommName(e.target.value)} placeholder="Commodity Name" className="w-full h-10 px-3 rounded-lg border text-sm" />
          <button type="submit" className="touch-btn w-full bg-fci-700 text-white text-sm">Save Commodity</button>
        </form>
      </div>
    </div>
  );
};
