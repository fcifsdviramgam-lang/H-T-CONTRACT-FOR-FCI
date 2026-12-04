import { AddContractForm } from "../components/AddContractForm";
import React, { useEffect, useRef, useState } from "react";
import { Download, Printer } from "lucide-react";
import { apiFetch, downloadFile } from "../services/api";
import { AuthUser, MasterBundle } from "../types";

const WORK_MODULES = [
  ["dashboard", "Dashboard"], ["receipt", "Receipt Operation"], ["issue", "Issue Operation"],
  ["labour", "Labour Management"], ["truck", "Truck Management"],
] as const;

export const UserManagementPage: React.FC<{ masters: MasterBundle }> = ({ masters }) => {
  const [users, setUsers] = useState<AuthUser[]>([]);
  const [username, setUsername] = useState("");
  const [fullName, setFullName] = useState("");
  const [tempPass, setTempPass] = useState("");
  const [roleCode, setRoleCode] = useState("FIELD_USER");
  const [depotId, setDepotId] = useState("");
  const [newModules, setNewModules] = useState<string[]>(WORK_MODULES.map(([code]) => code));
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [editing, setEditing] = useState<AuthUser | null>(null);
  const [selectedDepots, setSelectedDepots] = useState<number[]>([]);
  const [selectedModules, setSelectedModules] = useState<string[]>([]);
  const [savingDepots, setSavingDepots] = useState(false);

  const load = async () => setUsers(await apiFetch<AuthUser[]>("/api/v1/users"));
  useEffect(() => {
    void load().catch((e) => setErr(e.message || "Could not load user accounts."));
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
          module_permissions: roleCode === "FIELD_USER" ? newModules : WORK_MODULES.map(([code]) => code),
          locations: depotId ? [{ depot_id: Number(depotId) }] : [],
        }),
      });
      setUsername("");
      setFullName("");
      setTempPass("");
      setMsg("User account created.");
      await load();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const locationDepot = (loc: AuthUser["locations"][number]) =>
    loc.depot_id ?? masters.sidings.find((s) => s.id === loc.railway_siding_id)?.depot_id;
  const assignedDepots = (u: AuthUser) => Array.from(new Set(
    u.locations.map(locationDepot).filter((id): id is number => id != null)
  ));

  const editDepots = (u: AuthUser) => {
    setEditing(u);
    setSelectedDepots(assignedDepots(u));
    setSelectedModules(u.module_permissions || []);
    setErr("");
    setMsg("");
  };

  async function saveDepots(e: React.FormEvent) {
    e.preventDefault();
    if (!editing || savingDepots) return;
    setSavingDepots(true);
    setErr("");
    const knownDepots = new Set(masters.depots.map((depot) => depot.id));
    const existing = editing.locations.filter((loc) => {
      const id = locationDepot(loc);
      return id == null || !knownDepots.has(id) || selectedDepots.includes(id);
    });
    const priorDepots = assignedDepots(editing);
    const locations = [
      ...existing.map((loc) => ({ depot_id: loc.depot_id, railway_siding_id: loc.railway_siding_id, location_label: loc.location_label })),
      ...selectedDepots.filter((id) => !priorDepots.includes(id)).map((depot_id) => ({ depot_id })),
    ];
    try {
      await apiFetch(`/api/v1/users/${editing.id}`, { method: "PATCH", body: JSON.stringify({ locations, module_permissions: selectedModules }) });
      setMsg(`Work access updated for ${editing.username}. Ask the user to select Refresh access or sign in again.`);
      setEditing(null);
      await load();
    } catch (err) {
      setErr(err instanceof Error ? err.message : "Could not update work access.");
    } finally {
      setSavingDepots(false);
    }
  }

  const toggleStatus = async (u: any) => {
    const next = u.status === "ACTIVE" ? "SUSPENDED" : "ACTIVE";
    await apiFetch(`/api/v1/users/${u.id}`, { method: "PATCH", body: JSON.stringify({ status: next }) });
    load();
  };

  const resetPassword = async (u: any) => {
    const pw = window.prompt(`Enter new temporary password (8+ chars) for ${u.username}:`);
    if (!pw) return;
    setErr("");
    try {
      await apiFetch(`/api/v1/users/${u.id}/reset-password`, {
        method: "POST",
        body: JSON.stringify({ new_temporary_password: pw, must_change_password: true }),
      });
      setMsg(`Password reset for ${u.username}.`);
    } catch (e: any) {
      setErr(e.message);
    }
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
        <select aria-label="Assigned depot" required={roleCode === "FIELD_USER"} value={depotId} onChange={(e) => setDepotId(e.target.value)} className="h-10 px-2 rounded-lg border text-sm bg-white">
          <option value="">Assigned Depot</option>
          {masters.depots.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
        </select>
        {roleCode === "FIELD_USER" && <fieldset className="sm:col-span-3 lg:col-span-6 flex flex-wrap gap-3 text-sm">
          <legend className="font-semibold mb-2">User work functions</legend>
          {WORK_MODULES.map(([code, label]) => <label key={code} className="flex items-center gap-1.5">
            <input type="checkbox" checked={newModules.includes(code)} onChange={(e) => setNewModules(e.target.checked ? [...newModules, code] : newModules.filter((item) => item !== code))} />{label}
          </label>)}
          <p className="w-full text-xs text-slate-600">Users record work only within administrator-created movements in their assigned depots. Movement creation is administrator-only.</p>
        </fieldset>}
        <button type="submit" className="h-10 rounded-lg bg-fci-700 text-white text-sm font-medium">Create User</button>
      </form>

      {editing && <form aria-label="Edit user work access" onSubmit={saveDepots}
        className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
        <h3 className="text-sm font-semibold">Edit work access for {editing.username}</h3>
        <p className="text-sm text-slate-600">Field users with no assigned depot cannot see or change depot operations.</p>
        <fieldset className="flex flex-wrap gap-3 text-sm" disabled={savingDepots}>
          <legend className="font-semibold mb-2">Assigned depots</legend>
          {masters.depots.map((depot) => <label key={depot.id} className="flex items-center gap-1.5">
            <input type="checkbox" checked={selectedDepots.includes(depot.id)} onChange={(event) =>
              setSelectedDepots(event.target.checked ? [...selectedDepots, depot.id] : selectedDepots.filter((id) => id !== depot.id))} />
            {depot.name}
          </label>)}
        </fieldset>
        <fieldset className="flex flex-wrap gap-3 text-sm" disabled={savingDepots}>
          <legend className="font-semibold mb-2">User work functions</legend>
          {WORK_MODULES.map(([code, label]) => <label key={code} className="flex items-center gap-1.5">
            <input type="checkbox" checked={selectedModules.includes(code)} onChange={(e) => setSelectedModules(e.target.checked ? [...selectedModules, code] : selectedModules.filter((item) => item !== code))} />{label}
          </label>)}
        </fieldset>
        <p className="text-xs text-slate-600">Enabling Receipt or Issue lets this user work on administrator-created movements. It does not allow movement creation.</p>
        <div className="flex gap-2">
          <button type="submit" disabled={savingDepots} className="touch-btn bg-fci-700 text-white text-sm">Save work access</button>
          <button type="button" disabled={savingDepots} className="touch-btn border text-sm" onClick={() => setEditing(null)}>Cancel</button>
        </div>
      </form>}
      <div className="bg-white rounded-xl border border-slate-200 p-4 overflow-x-auto">
        <table className="w-full text-xs border-collapse">
          <thead>
            <tr className="bg-slate-100 text-left">
              <th className="p-2 border">Username</th>
              <th className="p-2 border">Name</th>
              <th className="p-2 border">Role</th>
              <th className="p-2 border">Depots</th>
              <th className="p-2 border">Work functions</th>
              <th className="p-2 border">Status</th>
              <th className="p-2 border">Actions</th>
            </tr>
          </thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.id}>
                <td className="p-2 border font-semibold">{u.username}</td>
                <td className="p-2 border">{u.full_name}</td>
                <td className="p-2 border">{u.role}</td>
                <td className="p-2 border">{u.role === "ADMIN" ? "All" : assignedDepots(u).map((id) =>
                  masters.depots.find((depot) => depot.id === id)?.name ?? `Depot #${id}`).join(", ") || "Unassigned"}</td>
                <td className="p-2 border">{u.role === "ADMIN" ? "All" : WORK_MODULES.filter(([code]) => u.module_permissions?.includes(code)).map(([, label]) => label).join(", ") || "No work functions enabled"}</td>
                <td className="p-2 border">{u.status}</td>
                <td className="p-2 border">
                  <div className="flex flex-wrap gap-1.5">
                  {u.role !== "ADMIN" && <button type="button" onClick={() => editDepots(u)}
                    className="px-2.5 py-1 rounded bg-fci-700 text-white">Edit work access</button>}
                  <button onClick={() => toggleStatus(u)} className="px-2.5 py-1 rounded bg-slate-800 text-white">
                    {u.status === "ACTIVE" ? "Suspend" : "Activate"}
                  </button>
                  <button onClick={() => resetPassword(u)} className="px-2.5 py-1 rounded bg-amber-600 text-white">Reset Password</button>
                  </div>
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
  const [applied, setApplied] = useState<{ type: string; query: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const request = useRef(0);

  const load = async (type = reportType, page = 1, appliedQuery?: string) => {
    const seq = ++request.current;
    setBusy(true);
    setError("");
    if (appliedQuery === undefined && dateFrom && dateTo && dateFrom > dateTo) {
      setData(null);
      setApplied(null);
      setBusy(false);
      setError("Start date cannot be after end date.");
      return;
    }
    const qs = new URLSearchParams(appliedQuery);
    if (appliedQuery === undefined) {
      if (dateFrom) qs.set("date_from", dateFrom);
      if (dateTo) qs.set("date_to", dateTo);
      if (search.trim()) qs.set("search", search.trim());
    }
    const query = qs.toString();
    if (page === 1) {
      setApplied(null);
      setData(null);
    }
    qs.set("page", String(page));
    try {
      const result = await apiFetch(`/api/v1/reports/${type}?${qs}`);
      if (seq !== request.current) return;
      setData(result);
      setApplied({ type, query });
    } catch (err) {
      if (seq === request.current) setError(err instanceof Error ? err.message : "Report could not load.");
    } finally {
      if (seq === request.current) setBusy(false);
    }
  };

  useEffect(() => { void load(); return () => { request.current += 1; }; }, [reportType]);

  async function exportReport(format: "pdf" | "excel") {
    if (!applied || busy) return;
    setError("");
    try {
      await downloadFile(`/api/v1/reports/${applied.type}/export/${format}?${applied.query}`,
        `${applied.type}.${format === "pdf" ? "pdf" : "xlsx"}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Report could not download.");
    }
  }

  const reportOptions = [
    ["daily_receipt", "Daily Receipt Report"],
    ["daily_issue", "Daily Issue Report"],
    ["wagon_handling", "Wagon-Wise Handling Report"],
    ["pending_wagons", "Pending Wagon Report"],
    ["quantity_discrepancy", "Quantity Discrepancy Report"],
    ["truck_movement", "Truck-Wise Movement Report"],
    ["pending_truck_trips", "Pending Truck Trip Report"],
    ["activity_handling", "Activity-Wise Bag Handling Report"],
    ["rake_handling", "Rake-Wise Verified Handling"],
    ["commodity_handling", "Commodity-Wise Verified Handling"],
    ["godown_activity", "Godown-Wise Verified Activity"],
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
        <select aria-label="Report type" value={reportType} onChange={(e) => setReportType(e.target.value)} className="h-10 px-3 rounded-lg border text-sm bg-white">
          {reportOptions.map(([k, lbl]) => <option key={k} value={k}>{lbl}</option>)}
        </select>
        <input aria-label="From date" type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} className="h-10 px-2 rounded-lg border text-sm" />
        <input aria-label="To date" type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} className="h-10 px-2 rounded-lg border text-sm" />
        <input aria-label="Search report" maxLength={160} value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search..." className="h-10 px-3 rounded-lg border text-sm" />
        <button disabled={busy} onClick={() => void load()} className="h-10 px-4 rounded-lg bg-fci-700 text-white text-sm font-medium">{busy ? "Loading…" : "Run"}</button>
        <button disabled={!applied || busy} onClick={() => void exportReport("pdf")} className="h-10 px-3 rounded-lg bg-slate-800 text-white text-xs inline-flex items-center gap-1">
          <Download className="w-3.5 h-3.5" /> PDF
        </button>
        <button disabled={!applied || busy} onClick={() => void exportReport("excel")} className="h-10 px-3 rounded-lg bg-slate-200 text-slate-800 text-xs font-medium">Excel</button>
        <button disabled={!data || busy} onClick={() => window.print()} className="h-10 px-3 rounded-lg border text-xs inline-flex items-center gap-1">
          <Printer className="w-3.5 h-3.5" /> Print A4
        </button>
      </div>

      {error && <p role="alert" className="p-3 rounded-lg border border-red-200 bg-red-50 text-sm text-red-800">{error}</p>}
      {data && applied && (
        <div className="bg-white rounded-xl border border-slate-200 p-4 overflow-x-auto">
          <h3 className="text-base font-bold text-slate-900 mb-3">{data.title} ({data.total_count} records)</h3>
          <p className="text-xs text-slate-600 mb-2">Downloads include all matching records using the filters last applied.</p>
          {["rake_handling", "commodity_handling", "godown_activity"].includes(applied.type) && (
            <p className="text-xs text-slate-600 mb-2">Verified and approved handling entries only. Bags handled can include repeated handling steps and are not physical stock movements. Missing links are shown rather than guessed.</p>
          )}
          {data.total_count === 0 && <p className="text-sm text-slate-700 py-2">No records match these filters.</p>}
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
          {data.total_count > data.page_size && <div className="no-print flex flex-wrap items-center gap-2 py-3 text-sm">
            <button className="rounded border px-3 py-1 disabled:opacity-50" disabled={busy || data.page <= 1}
              onClick={() => void load(applied.type, data.page - 1, applied.query)}>Previous page</button>
            <span>Page {data.page} of {Math.ceil(data.total_count / data.page_size)}</span>
            <button className="rounded border px-3 py-1 disabled:opacity-50" disabled={busy || data.page * data.page_size >= data.total_count}
              onClick={() => void load(applied.type, data.page + 1, applied.query)}>Next page</button>
          </div>}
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

export const SettingsPage: React.FC<{ masters: MasterBundle; onRefreshMasters: () => Promise<void> }> = ({ masters, onRefreshMasters }) => {
  const [depotCode, setDepotCode] = useState("");
  const [depotName, setDepotName] = useState("");
  const [sidingCode, setSidingCode] = useState("");
  const [sidingName, setSidingName] = useState("");
  const [stationName, setStationName] = useState("");
  const [sidingDepotId, setSidingDepotId] = useState("");
  const [existingSidingId, setExistingSidingId] = useState("");
  const [existingSidingDepotId, setExistingSidingDepotId] = useState("");
  const [godownDepotId, setGodownDepotId] = useState("");
  const [godownNo, setGodownNo] = useState("");
  const [ctrCode, setCtrCode] = useState("");
  const [ctrName, setCtrName] = useState("");
  const [commCode, setCommCode] = useState("");
  const [commName, setCommName] = useState("");
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const run = async (fn: () => Promise<void>, okMsg: string) => {
    setErr("");
    setMsg("");
    try {
      await fn();
      setMsg(okMsg);
      try {
        await onRefreshMasters();
      } catch {
        setErr("Saved, but the Master lists could not refresh. Use Refresh master data before adding another entry.");
      }
    } catch (e: any) {
      setErr(e.message);
    }
  };

  return (
    <div className="space-y-5">
      <button type="button" onClick={async () => {
        setErr("");
        try { await onRefreshMasters(); }
        catch { setErr("Could not refresh Master data. Check your connection and try again."); }
      }} className="touch-btn bg-white border text-fci-700 text-sm">Refresh master data</button>
      {msg && <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-sm text-emerald-800">{msg}</div>}
      {err && <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-sm text-red-700">{err}</div>}
      <AddContractForm masters={masters} onSaved={onRefreshMasters} />
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        <form onSubmit={(e) => { e.preventDefault(); run(async () => { await apiFetch("/api/v1/masters/depots", { method: "POST", body: JSON.stringify({ code: depotCode, name: depotName }) }); setDepotCode(""); setDepotName(""); }, "Depot added."); }} className="bg-white rounded-xl border border-slate-200 p-4 space-y-2">
          <h4 className="text-sm font-bold">Add Depot ({masters.depots.length})</h4>
          <input required value={depotCode} onChange={(e) => setDepotCode(e.target.value)} placeholder="Depot Code" className="w-full h-10 px-3 rounded-lg border text-sm" />
          <input required value={depotName} onChange={(e) => setDepotName(e.target.value)} placeholder="Depot Name" className="w-full h-10 px-3 rounded-lg border text-sm" />
          <button type="submit" className="touch-btn w-full bg-fci-700 text-white text-sm">Save Depot</button>
        </form>

        <form onSubmit={(e) => { e.preventDefault(); run(async () => { await apiFetch("/api/v1/masters/sidings", { method: "POST", body: JSON.stringify({ code: sidingCode, name: sidingName, station_name: stationName, depot_id: Number(sidingDepotId) }) }); setSidingCode(""); setSidingName(""); setStationName(""); }, "Railway siding added. Select its depot in Receipt to see it."); }} className="bg-white rounded-xl border border-slate-200 p-4 space-y-2">
          <h4 className="text-sm font-bold">Add Railway Siding ({masters.sidings.length})</h4>
          <select aria-label="Railway siding depot" required value={sidingDepotId} onChange={(e) => setSidingDepotId(e.target.value)} className="w-full h-10 px-3 rounded-lg border text-sm bg-white">
            <option value="">Select Depot</option>
            {masters.depots.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select>
          <input required value={sidingCode} onChange={(e) => setSidingCode(e.target.value)} placeholder="Siding Code" className="w-full h-10 px-3 rounded-lg border text-sm" />
          <input required value={sidingName} onChange={(e) => setSidingName(e.target.value)} placeholder="Goods Shed / Siding Name" className="w-full h-10 px-3 rounded-lg border text-sm" />
          <input required value={stationName} onChange={(e) => setStationName(e.target.value)} placeholder="Railway Station Name" className="w-full h-10 px-3 rounded-lg border text-sm" />
          <button type="submit" className="touch-btn w-full bg-fci-700 text-white text-sm">Save Siding</button>
        </form>

        <form onSubmit={(e) => { e.preventDefault(); run(async () => { await apiFetch("/api/v1/masters/godowns", { method: "POST", body: JSON.stringify({ depot_id: Number(godownDepotId), godown_number: godownNo }) }); setGodownNo(""); }, "Godown added."); }} className="bg-white rounded-xl border border-slate-200 p-4 space-y-2">
          <h4 className="text-sm font-bold">Add Godown ({masters.godowns.length})</h4>
          <select required value={godownDepotId} onChange={(e) => setGodownDepotId(e.target.value)} className="w-full h-10 px-3 rounded-lg border text-sm bg-white">
            <option value="">Select Depot</option>
            {masters.depots.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select>
          <input required value={godownNo} onChange={(e) => setGodownNo(e.target.value)} placeholder="Godown Number (e.g. G-01)" className="w-full h-10 px-3 rounded-lg border text-sm" />
          <button type="submit" className="touch-btn w-full bg-fci-700 text-white text-sm">Save Godown</button>
        </form>

        <form onSubmit={(e) => { e.preventDefault(); run(async () => { await apiFetch("/api/v1/masters/contractors", { method: "POST", body: JSON.stringify({ code: ctrCode, name: ctrName }) }); setCtrCode(""); setCtrName(""); }, "Contractor added."); }} className="bg-white rounded-xl border border-slate-200 p-4 space-y-2">
          <h4 className="text-sm font-bold">Add Contractor ({masters.contractors.length})</h4>
          <input required value={ctrCode} onChange={(e) => setCtrCode(e.target.value)} placeholder="Contractor Code" className="w-full h-10 px-3 rounded-lg border text-sm" />
          <input required value={ctrName} onChange={(e) => setCtrName(e.target.value)} placeholder="Contractor Name" className="w-full h-10 px-3 rounded-lg border text-sm" />
          <button type="submit" className="touch-btn w-full bg-fci-700 text-white text-sm">Save Contractor</button>
        </form>

        <form onSubmit={(e) => { e.preventDefault(); run(async () => { await apiFetch("/api/v1/masters/commodities", { method: "POST", body: JSON.stringify({ code: commCode, name: commName }) }); setCommCode(""); setCommName(""); }, "Commodity added."); }} className="bg-white rounded-xl border border-slate-200 p-4 space-y-2">
          <h4 className="text-sm font-bold">Add Commodity ({masters.commodities.length})</h4>
          <input required value={commCode} onChange={(e) => setCommCode(e.target.value)} placeholder="Commodity Code" className="w-full h-10 px-3 rounded-lg border text-sm" />
          <input required value={commName} onChange={(e) => setCommName(e.target.value)} placeholder="Commodity Name" className="w-full h-10 px-3 rounded-lg border text-sm" />
          <button type="submit" className="touch-btn w-full bg-fci-700 text-white text-sm">Save Commodity</button>
        </form>
      </div>
      {masters.sidings.some((s) => s.depot_id == null) && <form onSubmit={(e) => {
        e.preventDefault();
        run(async () => {
          await apiFetch(`/api/v1/masters/sidings/${existingSidingId}/depot`, {
            method: "PATCH", body: JSON.stringify({ depot_id: Number(existingSidingDepotId) }),
          });
          setExistingSidingId("");
        }, "Railway siding linked. Select its depot in Receipt to see it.");
      }} className="bg-white rounded-xl border border-amber-200 p-4 space-y-2">
        <h4 className="text-sm font-bold">Link existing railway siding to a depot</h4>
        <p className="text-sm text-slate-600">Sidings previously saved without a depot do not appear in Receipt. Select the correct depot to make them available.</p>
        <select aria-label="Unlinked railway siding" required value={existingSidingId} onChange={(e) => setExistingSidingId(e.target.value)} className="w-full h-10 px-3 rounded-lg border text-sm bg-white">
          <option value="">Select Railway Siding</option>
          {masters.sidings.filter((s) => s.depot_id == null).map((s) => <option key={s.id} value={s.id}>{s.name} · {s.station_name}</option>)}
        </select>
        <select aria-label="Existing siding depot" required value={existingSidingDepotId} onChange={(e) => setExistingSidingDepotId(e.target.value)} className="w-full h-10 px-3 rounded-lg border text-sm bg-white">
          <option value="">Select Depot</option>
          {masters.depots.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
        </select>
        <button type="submit" className="touch-btn bg-fci-700 text-white text-sm">Link Siding</button>
      </form>}
    </div>
  );
};
