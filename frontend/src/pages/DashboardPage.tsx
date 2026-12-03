import { localDate, formatMoney } from "../services/format";
import { SafeForm } from "../components/SafeForm";
import React, { useEffect, useState, useRef } from "react";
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
  const [dateFilter, setDateFilter] = useState(localDate());
  const [depotId, setDepotId] = useState("");
  const [contractorId, setContractorId] = useState("");
  const [commodityId, setCommodityId] = useState("");
  const [opKind, setOpKind] = useState("");
  const [drillMetric, setDrillMetric] = useState<string | null>(null);
  const [drillRows, setDrillRows] = useState<any[]>([]);
  const [aiQuestion, setAiQuestion] = useState("");
  const [aiAnswer, setAiAnswer] = useState<{ answer: string; data?: any } | null>(null);
  const currentRequest = useRef<AbortController | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const loadSummary = async () => {
    currentRequest.current?.abort();
    const request = new AbortController();
    currentRequest.current = request;
    setLoading(true);
    setError("");
    try {
      const qs = new URLSearchParams();
      if (dateFilter) qs.set("target_date", dateFilter);
      if (depotId) qs.set("depot_id", depotId);
      if (contractorId) qs.set("contractor_id", contractorId);
      if (commodityId) qs.set("commodity_id", commodityId);
      if (opKind) qs.set("operation_kind", opKind);
      const data = await apiFetch<DashboardSummary>(`/api/v1/dashboard/summary?${qs.toString()}`, { signal: request.signal });
      if (!request.signal.aborted) setSummary(data);
    } catch (cause: any) {
      if (!request.signal.aborted) setError(cause.message);
    } finally {
      if (!request.signal.aborted) setLoading(false);
    }
  };

  useEffect(() => {
    loadSummary();
    return () => currentRequest.current?.abort();
  }, [dateFilter, depotId, contractorId, commodityId, opKind]);

  const openDrilldown = async (metric: string) => {
    try {
      const filters = new URLSearchParams();
      if (depotId) filters.set("depot_id", depotId);
      if (contractorId) filters.set("contractor_id", contractorId);
      if (commodityId) filters.set("commodity_id", commodityId);
      if (opKind) filters.set("operation_kind", opKind);
      const rows = await apiFetch<any[]>(`/api/v1/dashboard/drilldown/${metric}?${filters}`);
      setDrillMetric(metric);
      setDrillRows(rows);
    } catch {
      // Non-drilldown KPI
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
  const cards = k
    ? [
        { label: "Today's Receipt Bags", value: k.today_receipt_bags.toLocaleString(), metric: null, tone: "border-emerald-200 bg-emerald-50/40" },
        { label: "Today's Issue Bags", value: k.today_issue_bags.toLocaleString(), metric: null, tone: "border-sky-200 bg-sky-50/40" },
        { label: "Total Handled (MT)", value: k.total_quantity_handled_mt, metric: null, tone: "border-slate-200 bg-white" },
        { label: "Active Railway Rakes", value: k.active_railway_rakes, metric: null, tone: "border-slate-200 bg-white" },
        { label: "Total Wagons", value: k.total_wagons, metric: null, tone: "border-slate-200 bg-white" },
        { label: "Completed Wagons", value: k.completed_wagons, metric: "completed_wagons", tone: "border-emerald-200 bg-white" },
        { label: "Pending Wagons", value: k.pending_wagons, metric: "pending_wagons", tone: "border-amber-200 bg-amber-50/40" },
        { label: "Trucks Available", value: k.trucks_available, metric: "trucks_available", tone: "border-slate-200 bg-white" },
        { label: "Trucks Loading", value: k.trucks_under_loading, metric: null, tone: "border-slate-200 bg-white" },
        { label: "Trucks Unloading", value: k.trucks_under_unloading, metric: null, tone: "border-slate-200 bg-white" },
        { label: "Completed Truck Trips", value: k.completed_truck_trips, metric: null, tone: "border-slate-200 bg-white" },
        { label: "Available Labour Gangs", value: k.available_labour_gangs, metric: "available_labour_gangs", tone: "border-emerald-200 bg-white" },
        { label: "Engaged Labour Gangs", value: k.engaged_labour_gangs, metric: "engaged_labour_gangs", tone: "border-amber-200 bg-white" },
        { label: "Labour Attendance Today", value: k.total_labour_attendance, metric: null, tone: "border-slate-200 bg-white" },
        { label: "Pending Approvals", value: k.pending_operational_approvals, metric: "pending_operational_approvals", tone: "border-rose-200 bg-rose-50/40" },
        { label: "Pending Workslips", value: k.pending_workslips, metric: "pending_workslips", tone: "border-amber-200 bg-white" },
        { label: "Generated Workslips", value: k.generated_workslips, metric: null, tone: "border-slate-200 bg-white" },
        { label: "Pending Bills", value: k.pending_contractor_bills, metric: "pending_contractor_bills", tone: "border-amber-200 bg-white" },
        { label: "Approved Bills", value: k.approved_contractor_bills, metric: null, tone: "border-emerald-200 bg-white" },
        { label: "Total Bill Amount (INR)", value: `₹${formatMoney(k.total_bill_amount)}`, metric: null, tone: "border-fci-600/30 bg-fci-50" },
      ]
    : [];

  return (
    <div className="space-y-5">
      {error && <p role="alert" className="text-red-700">{error}</p>}
      {/* Filters */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 flex flex-wrap items-end gap-3">
        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">Date</label>
          <input type="date" value={dateFilter} onChange={(e) => setDateFilter(e.target.value)} className="h-10 px-3 rounded-lg border border-slate-300 text-sm" />
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">Depot</label>
          <select value={depotId} onChange={(e) => setDepotId(e.target.value)} className="h-10 px-3 rounded-lg border border-slate-300 text-sm bg-white">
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
        <button onClick={loadSummary} className="h-10 px-4 rounded-lg bg-fci-700 text-white text-sm font-medium flex items-center gap-1.5">
          <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} /> Refresh
        </button>
      </div>

      {/* 20 KPI Cards with Click-to-Drilldown */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
        {cards.map((c) => (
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
          <SafeForm onSubmit={askAI} className="flex gap-2">
            <input
              type="text"
              value={aiQuestion}
              onChange={(e) => setAiQuestion(e.target.value)}
              placeholder="Ask e.g. 'How many bags were handled today?', 'Which wagons are pending?', 'Which approved workslips are not billed?'"
              className="flex-1 h-10 px-3 rounded-lg border border-slate-300 text-sm"
            />
            <button type="submit" className="px-4 h-10 rounded-lg bg-fci-700 text-white text-sm font-medium">Ask</button>
          </SafeForm>
          {aiAnswer && (
            <div className="p-3 rounded-lg bg-fci-50 border border-fci-600/20 text-sm text-slate-800">
              {aiAnswer.answer}
            </div>
          )}
        </div>
      )}

      {/* Drill-Down Modal */}
      {drillMetric && (
        <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-3xl w-full max-h-[80vh] flex flex-col overflow-hidden">
            <div className="p-4 border-b border-slate-200 flex items-center justify-between">
              <h3 className="font-semibold text-slate-900">Drill-Down: {drillMetric.replace(/_/g, " ").toUpperCase()}</h3>
              <button onClick={() => setDrillMetric(null)} className="p-1 rounded-lg hover:bg-slate-100"><X className="w-5 h-5" /></button>
            </div>
            <div className="p-4 overflow-auto">
              {drillRows.length === 0 ? (
                <p className="text-sm text-slate-500">No matching records found.</p>
              ) : (
                <table className="w-full text-xs border-collapse">
                  <thead>
                    <tr className="bg-slate-100 text-left">
                      {Object.keys(drillRows[0]).map((col) => (
                        <th key={col} className="p-2 border border-slate-200 font-semibold">{col}</th>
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
          </div>
        </div>
      )}
    </div>
  );
};
