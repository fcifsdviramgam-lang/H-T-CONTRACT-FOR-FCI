import React, { useCallback, useEffect, useRef, useState } from "react";
import { RefreshCw, Bot, X } from "lucide-react";
import { apiFetch } from "../services/api";
import { AuthUser, DashboardSummary, Language, MasterBundle } from "../types";
import { t } from "../i18n/translations";

interface DashboardPageProps {
  user: AuthUser;
  masters: MasterBundle;
  lang: Language;
}

export const DashboardPage: React.FC<DashboardPageProps> = ({ user, masters, lang }) => {
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [dateFilter, setDateFilter] = useState(() => new Intl.DateTimeFormat("sv-SE", {
    timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit",
  }).format(new Date()));
  const [depotId, setDepotId] = useState("");
  const [contractorId, setContractorId] = useState("");
  const [commodityId, setCommodityId] = useState("");
  const [opKind, setOpKind] = useState("");
  const [sidingId, setSidingId] = useState("");
  const [rakeInput, setRakeInput] = useState("");
  const [rakeFilter, setRakeFilter] = useState("");
  const [createdBy, setCreatedBy] = useState("");
  const [users, setUsers] = useState<AuthUser[]>([]);
  const [usersError, setUsersError] = useState("");
  const [activeQuery, setActiveQuery] = useState("");
  const [error, setError] = useState("");
  const [drillError, setDrillError] = useState("");
  const [drillLoading, setDrillLoading] = useState(false);
  const [drillPage, setDrillPage] = useState(0);
  const [hasNextDrill, setHasNextDrill] = useState(false);
  const summaryCall = useRef(0);
  const drillCall = useRef(0);
  const isAdmin = user.role === "ADMIN";
  const [drillMetric, setDrillMetric] = useState<string | null>(null);
  const [drillRows, setDrillRows] = useState<any[]>([]);
  const [aiQuestion, setAiQuestion] = useState("");
  const [aiAnswer, setAiAnswer] = useState<{ answer: string; data?: any } | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const timeout = window.setTimeout(() => setRakeFilter(rakeInput.trim()), 300);
    return () => window.clearTimeout(timeout);
  }, [rakeInput]);

  useEffect(() => {
    if (!isAdmin) return;
    let cancelled = false;
    apiFetch<AuthUser[]>("/api/v1/users").then((entries) => {
      if (!cancelled) setUsers(entries);
    }).catch(() => {
      if (!cancelled) setUsersError("The operation creator list could not load.");
    });
    return () => { cancelled = true; };
  }, [isAdmin]);

  const closeDrilldown = useCallback(() => {
    drillCall.current++;
    setDrillMetric(null);
    setDrillLoading(false);
  }, []);

  const loadSummary = useCallback(async () => {
    const call = ++summaryCall.current;
    closeDrilldown();
    setLoading(true);
    setError("");
    setSummary(null);
    try {
      const qs = new URLSearchParams();
      for (const [key, value] of [
        ["target_date", dateFilter], ["depot_id", depotId], ["contractor_id", contractorId],
        ["commodity_id", commodityId], ["operation_kind", opKind], ["railway_siding_id", sidingId],
        ["rake_number", rakeFilter], ["user_id", isAdmin ? createdBy : ""],
      ]) if (value) qs.set(key, value);
      const data = await apiFetch<DashboardSummary>(`/api/v1/dashboard/summary?${qs}`);
      if (call !== summaryCall.current) return;
      setSummary(data);
      setActiveQuery(qs.toString());
    } catch (err) {
      if (call === summaryCall.current) setError(err instanceof Error ? err.message : "Dashboard could not load.");
    } finally {
      if (call === summaryCall.current) setLoading(false);
    }
  }, [closeDrilldown, commodityId, contractorId, createdBy, dateFilter, depotId, isAdmin, opKind, rakeFilter, sidingId]);

  useEffect(() => {
    void loadSummary();
    return () => { summaryCall.current++; drillCall.current++; };
  }, [loadSummary]);

  const openDrilldown = async (metric: string, page = 0) => {
    const call = ++drillCall.current;
    const qs = new URLSearchParams(activeQuery);
    qs.set("offset", String(page * 100));
    qs.set("limit", "101");
    setDrillMetric(metric);
    setDrillPage(page);
    setDrillRows([]);
    setDrillError("");
    setHasNextDrill(false);
    setDrillLoading(true);
    try {
      const rows = await apiFetch<any[]>(`/api/v1/dashboard/drilldown/${metric}?${qs}`);
      if (call !== drillCall.current) return;
      setHasNextDrill(rows.length > 100);
      setDrillRows(rows.slice(0, 100).map(({ id: _id, ...row }) => row));
    } catch (err) {
      if (call === drillCall.current) setDrillError(err instanceof Error ? err.message : "The matching records could not load.");
    } finally {
      if (call === drillCall.current) setDrillLoading(false);
    }
  };

  const askAI = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!aiQuestion.trim()) return;
    const res = await apiFetch<{ answer: string; data?: any }>("/api/v1/ai/query", {
      method: "POST",
      body: JSON.stringify({ question: aiQuestion }),
    });
    setAiAnswer(res);
  };

  const k = summary?.kpis;
  const finance = ["pending_workslips", "generated_workslips", "pending_contractor_bills", "approved_contractor_bills", "total_bill_amount"];
  const cards = k
    ? [
        { label: "Receipt Bags (selected date)", value: k.today_receipt_bags.toLocaleString(), metric: "today_receipt_bags", tone: "border-emerald-200 bg-emerald-50/40" },
        { label: "Issue Bags (selected date)", value: k.today_issue_bags.toLocaleString(), metric: "today_issue_bags", tone: "border-sky-200 bg-sky-50/40" },
        { label: "Physical Movement (MT, selected date)", value: k.total_quantity_handled_mt, metric: "total_quantity_handled_mt", tone: "border-slate-200 bg-white" },
        { label: "Active Railway Rakes", value: k.active_railway_rakes, metric: "active_railway_rakes", tone: "border-slate-200 bg-white" },
        { label: "Total Wagons", value: k.total_wagons, metric: "total_wagons", tone: "border-slate-200 bg-white" },
        { label: "Completed Wagons", value: k.completed_wagons, metric: "completed_wagons", tone: "border-emerald-200 bg-white" },
        { label: "Pending Wagons", value: k.pending_wagons, metric: "pending_wagons", tone: "border-amber-200 bg-amber-50/40" },
        { label: "Trucks Available", value: k.trucks_available, metric: "trucks_available", tone: "border-slate-200 bg-white" },
        { label: "Trucks Loading", value: k.trucks_under_loading, metric: "trucks_under_loading", tone: "border-slate-200 bg-white" },
        { label: "Trucks Unloading", value: k.trucks_under_unloading, metric: "trucks_under_unloading", tone: "border-slate-200 bg-white" },
        { label: "Completed Truck Trips", value: k.completed_truck_trips, metric: "completed_truck_trips", tone: "border-slate-200 bg-white" },
        { label: "Available Labour Gangs", value: k.available_labour_gangs, metric: "available_labour_gangs", tone: "border-emerald-200 bg-white" },
        { label: "Engaged Labour Gangs", value: k.engaged_labour_gangs, metric: "engaged_labour_gangs", tone: "border-amber-200 bg-white" },
        { label: "Labour Attendance (selected date)", value: k.total_labour_attendance, metric: "total_labour_attendance", tone: "border-slate-200 bg-white" },
        { label: "Pending Approvals", value: k.pending_operational_approvals, metric: "pending_operational_approvals", tone: "border-rose-200 bg-rose-50/40" },
        { label: "Pending Workslips", value: k.pending_workslips, metric: "pending_workslips", tone: "border-amber-200 bg-white" },
        { label: "Generated Workslips", value: k.generated_workslips, metric: "generated_workslips", tone: "border-slate-200 bg-white" },
        { label: "Pending Bills", value: k.pending_contractor_bills, metric: "pending_contractor_bills", tone: "border-amber-200 bg-white" },
        { label: "Approved Bills", value: k.approved_contractor_bills, metric: "approved_contractor_bills", tone: "border-emerald-200 bg-white" },
        { label: "Total Bill Amount (INR)", value: `₹${Number(k.total_bill_amount).toLocaleString()}`, metric: "total_bill_amount", tone: "border-fci-600/30 bg-fci-50" },
      ]
    : [];

  return (
    <div className="space-y-5">
      {/* Filters */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 flex flex-wrap items-end gap-3 [&>*]:min-w-0 [&>*]:max-w-full [&_select]:max-w-full [&_input]:max-w-full">
        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">Date</label>
          <input type="date" aria-label="Dashboard date" value={dateFilter} onChange={(e) => setDateFilter(e.target.value)} className="h-10 px-3 rounded-lg border border-slate-300 text-sm" />
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">Depot</label>
          <select aria-label="Dashboard depot" value={depotId} onChange={(e) => { setDepotId(e.target.value); setSidingId(""); }} className="h-10 px-3 rounded-lg border border-slate-300 text-sm bg-white">
            <option value="">All Depots</option>
            {masters.depots.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select>
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">Contractor</label>
          <select value={contractorId} onChange={(e) => setContractorId(e.target.value)} className="h-10 px-3 rounded-lg border border-slate-300 text-sm bg-white">
            <option value="">All Contractors</option>
            {masters.contractors.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">Commodity</label>
          <select value={commodityId} onChange={(e) => setCommodityId(e.target.value)} className="h-10 px-3 rounded-lg border border-slate-300 text-sm bg-white">
            <option value="">All Commodities</option>
            {masters.commodities.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">Operation</label>
          <select value={opKind} onChange={(e) => setOpKind(e.target.value)} className="h-10 px-3 rounded-lg border border-slate-300 text-sm bg-white">
            <option value="">All</option>
            <option value="RECEIPT">Receipt</option>
            <option value="ISSUE">Issue</option>
          </select>
        </div>
        <label className="text-xs font-medium text-slate-600">Railway siding
          <select aria-label="Railway siding" value={sidingId} onChange={(e) => setSidingId(e.target.value)}
            className="block h-10 max-w-full px-3 rounded-lg border border-slate-300 text-sm bg-white">
            <option value="">All sidings</option>
            {masters.sidings.filter((s) => !depotId || String(s.depot_id) === depotId)
              .map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
        </label>
        <label className="text-xs font-medium text-slate-600">Rake number
          <input aria-label="Rake number" value={rakeInput} maxLength={80} onChange={(e) => setRakeInput(e.target.value)}
            placeholder="Any rake" className="block h-10 max-w-full px-3 rounded-lg border border-slate-300 text-sm" />
        </label>
        {isAdmin && <label className="text-xs font-medium text-slate-600">Operation created by
          <select aria-label="Operation created by" value={createdBy} onChange={(e) => setCreatedBy(e.target.value)}
            className="block h-10 max-w-full px-3 rounded-lg border border-slate-300 text-sm bg-white">
            <option value="">Any user</option>
            {users.map((u) => <option key={u.id} value={u.id}>{u.full_name} ({u.username})</option>)}
          </select>
        </label>}
        <button disabled={loading} onClick={() => { if (rakeInput.trim() !== rakeFilter) setRakeFilter(rakeInput.trim()); else void loadSummary(); }} className="h-10 px-4 rounded-lg bg-fci-700 text-white text-sm font-medium flex items-center gap-1.5">
          <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} /> Refresh
        </button>
      </div>

      <p className="text-xs text-slate-600">The date applies to daily stock movement and attendance. Rake filtering includes only records linked to that rake. Fleet counts use contractor, gang counts use assigned location and contractor{isAdmin ? ", and financial cards show overall registers" : ""}.</p>
      {usersError && <p role="status" className="text-sm text-amber-800">{usersError}</p>}
      {error && <p role="alert" className="text-sm text-red-800">{error}</p>}
      {loading && <p role="status" className="text-sm text-slate-600">Loading dashboard…</p>}
      {/* KPI cards and corresponding records */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
        {cards.filter((c) => isAdmin || !finance.includes(c.metric)).map((c) => (
          <button
            key={c.label}
            type="button"
            onClick={() => c.metric && openDrilldown(c.metric)}
            className={`text-left p-3.5 rounded-xl border ${c.tone} ${c.metric ? "hover:ring-2 hover:ring-fci-600/30 cursor-pointer" : "cursor-default"} transition`}
          >
            <div className="text-xs text-slate-600 font-medium">{c.label}</div>
            <div className="text-xl font-bold text-slate-900 mt-1">{c.value}</div>
            {c.metric && <div className="text-[11px] text-fci-700 mt-1 font-medium">View records →</div>}
          </button>
        ))}
      </div>

      {/* Operation-wise Expenditure */}
      {summary && Object.keys(summary.operation_wise_expenditure).length > 0 && (
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <h3 className="text-sm font-semibold text-slate-800 mb-2">Operation-Wise Expenditure (Workslips)</h3>
          <div className="flex flex-wrap gap-3">
            {Object.entries(summary.operation_wise_expenditure).map(([kind, amt]) => (
              <div key={kind} className="px-4 py-2 rounded-lg bg-slate-50 border border-slate-200 text-sm">
                <span className="font-semibold text-slate-700">{kind}:</span> ₹{Number(amt).toLocaleString()}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Read-Only AI Operational Assistant (Admin Only) */}
      {user.role === "ADMIN" && (
        <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
          <div className="flex items-center gap-2">
            <Bot className="w-5 h-5 text-fci-700" />
            <h3 className="text-sm font-semibold text-slate-900">{t(lang, "aiAssistant")} (Read-Only Live DB)</h3>
          </div>
          <form onSubmit={askAI} className="flex gap-2">
            <input
              type="text"
              value={aiQuestion}
              onChange={(e) => setAiQuestion(e.target.value)}
              placeholder="Ask e.g. 'How many bags were handled today?', 'Which wagons are pending?', 'Which approved workslips are not billed?'"
              className="flex-1 h-10 px-3 rounded-lg border border-slate-300 text-sm"
            />
            <button type="submit" className="px-4 h-10 rounded-lg bg-fci-700 text-white text-sm font-medium">Ask</button>
          </form>
          {aiAnswer && (
            <div className="p-3 rounded-lg bg-fci-50 border border-fci-600/20 text-sm text-slate-800">
              {aiAnswer.answer}
            </div>
          )}
        </div>
      )}

      {/* Drill-Down Modal */}
      {drillMetric && (
        <div role="dialog" aria-modal="true" aria-label="Dashboard drill-down" className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-3xl w-full max-h-[80vh] flex flex-col overflow-hidden">
            <div className="p-4 border-b border-slate-200 flex items-center justify-between">
              <h3 className="font-semibold text-slate-900">Drill-Down: {drillMetric.replace(/_/g, " ").toUpperCase()}</h3>
              <button onClick={closeDrilldown} aria-label="Close records" className="p-1 rounded-lg hover:bg-slate-100"><X className="w-5 h-5" /></button>
            </div>
            <div className="p-4 overflow-auto">
              {drillLoading ? <p role="status" className="text-sm">Loading records…</p>
                : drillError ? <p role="alert" className="text-sm text-red-800">{drillError}</p>
                : drillRows.length === 0 ? (
                <p className="text-sm text-slate-500">No matching records found.</p>
              ) : (
                <table className="w-full text-xs border-collapse">
                  <thead>
                    <tr className="bg-slate-100 text-left">
                      {Object.keys(drillRows[0]).map((col) => (
                        <th key={col} className="p-2 border border-slate-200 font-semibold">{col.replace(/_/g, " ")}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {drillRows.map((row, i) => (
                      <tr key={i} className="border-b border-slate-100">
                        {Object.values(row).map((val, j) => (
                          <td key={j} className="p-2 border border-slate-200">{String(val ?? "-")}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
            {(drillPage > 0 || hasNextDrill) && <div className="pb-3 px-4 flex items-center justify-between text-sm">
              <button disabled={drillLoading || drillPage === 0} onClick={() => void openDrilldown(drillMetric, drillPage - 1)}>Previous</button>
              <span>Page {drillPage + 1}</span>
              <button disabled={drillLoading || !hasNextDrill} onClick={() => void openDrilldown(drillMetric, drillPage + 1)}>Next</button>
            </div>}
          </div>
        </div>
      )}
    </div>
  );
};
