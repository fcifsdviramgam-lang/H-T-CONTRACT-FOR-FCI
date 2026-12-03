import { localDate, formatMoney, subtractMoney } from "../services/format";
import { SafeForm } from "../components/SafeForm";
import React, { useEffect, useState } from "react";
import { Download, Printer } from "lucide-react";
import { apiFetch, downloadFile } from "../services/api";
import { MasterBundle } from "../types";

export const WorkslipManagementPage: React.FC<{ masters: MasterBundle }> = ({ masters }) => {
  const [page, setPage] = useState(0);
  const [list, setList] = useState<any[]>([]);
  const [contractorId, setContractorId] = useState("");
  const [contractId, setContractId] = useState("");
  const [depotId, setDepotId] = useState("");
  const [periodFrom, setPeriodFrom] = useState(localDate());
  const [periodTo, setPeriodTo] = useState(localDate());
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const load = async () => setList(await apiFetch<any[]>(`/api/v1/workslips?limit=200&offset=${page * 200}`));
  useEffect(() => {
    load();
  }, [page]);

  const generate = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr("");
    try {
      const ws = await apiFetch<any>("/api/v1/workslips/generate", {
        method: "POST",
        body: JSON.stringify({
          workslip_date: localDate(),
          contractor_id: Number(contractorId),
          contract_id: Number(contractId),
          depot_id: Number(depotId),
          period_from: periodFrom,
          period_to: periodTo,
          operation_kind: "COMBINED",
        }),
      });
      setMsg(`Generated ${ws.workslip_number} (₹${ws.total_amount})`);
      load();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const setStatus = async (id: number, status: string) => {
    setErr("");
    try {
      await apiFetch(`/api/v1/workslips/${id}/status`, { method: "POST", body: JSON.stringify({ status }) });
      setMsg(`Workslip status -> ${status}`);
      load();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  return (
    <div className="space-y-5">
      {msg && <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-sm text-emerald-800">{msg}</div>}
      {err && <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-sm text-red-700">{err}</div>}
      <SafeForm onSubmit={generate} className="bg-white rounded-xl border border-slate-200 p-4 grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-6 gap-3 items-end">
        <select required value={contractorId} onChange={(e) => setContractorId(e.target.value)} className="h-10 px-2 rounded-lg border text-sm bg-white">
          <option value="">Contractor</option>
          {masters.contractors.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
        <select required value={contractId} onChange={(e) => setContractId(e.target.value)} className="h-10 px-2 rounded-lg border text-sm bg-white">
          <option value="">Contract</option>
          {masters.contracts.map((c) => <option key={c.id} value={c.id}>{c.contract_number}</option>)}
        </select>
        <select required value={depotId} onChange={(e) => setDepotId(e.target.value)} className="h-10 px-2 rounded-lg border text-sm bg-white">
          <option value="">Depot</option>
          {masters.depots.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
        </select>
        <input type="date" value={periodFrom} onChange={(e) => setPeriodFrom(e.target.value)} className="h-10 px-2 rounded-lg border text-sm" />
        <input type="date" value={periodTo} onChange={(e) => setPeriodTo(e.target.value)} className="h-10 px-2 rounded-lg border text-sm" />
        <button type="submit" className="h-10 rounded-lg bg-fci-700 text-white text-sm font-medium">Generate Workslip</button>
      </SafeForm>

      <div className="bg-white rounded-xl border border-slate-200 p-4 overflow-x-auto">
        <table className="w-full text-xs border-collapse">
          <thead>
            <tr className="bg-slate-100 text-left">
              <th className="p-2 border">Workslip No</th>
              <th className="p-2 border">Date</th>
              <th className="p-2 border">Contractor</th>
              <th className="p-2 border">Bags</th>
              <th className="p-2 border">Amount (INR)</th>
              <th className="p-2 border">Status</th>
              <th className="p-2 border">Actions</th>
            </tr>
          </thead>
          <tbody>
            {list.map((w) => (
              <tr key={w.id}>
                <td className="p-2 border font-semibold">{w.workslip_number}</td>
                <td className="p-2 border">{w.workslip_date}</td>
                <td className="p-2 border">{w.contractor_name}</td>
                <td className="p-2 border">{w.total_bags}</td>
                <td className="p-2 border font-semibold">₹{formatMoney(w.total_amount)}</td>
                <td className="p-2 border">{w.status}</td>
                <td className="p-2 border flex flex-wrap gap-1.5">
                  {w.status === "DRAFT" && (
                    <button onClick={() => setStatus(w.id, "APPROVED")} className="px-2 py-1 rounded bg-emerald-700 text-white">Approve &amp; Lock</button>
                  )}
                  <button onClick={() => downloadFile(`/api/v1/workslips/${w.id}/export/pdf`, `${w.workslip_number}.pdf`)} className="px-2 py-1 rounded bg-slate-800 text-white inline-flex items-center gap-1">
                    <Download className="w-3 h-3" /> PDF
                  </button>
                  <button onClick={() => downloadFile(`/api/v1/workslips/${w.id}/export/excel`, `${w.workslip_number}.xlsx`)} className="px-2 py-1 rounded bg-slate-200 text-slate-800">Excel</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="flex gap-3 mt-3 items-center no-print"><button disabled={page === 0} onClick={() => setPage((value) => value - 1)} className="px-3 py-2 border rounded disabled:opacity-40">Previous workslips</button><span>Page {page + 1}</span><button disabled={list.length < 200} onClick={() => setPage((value) => value + 1)} className="px-3 py-2 border rounded disabled:opacity-40">More workslips</button></div>
      </div>
    </div>
  );
};

export const BillManagementPage: React.FC<{ masters: MasterBundle }> = ({ masters }) => {
  const [page, setPage] = useState(0);
  const [workslipSearch, setWorkslipSearch] = useState("");
  const [bills, setBills] = useState<any[]>([]);
  const [workslips, setWorkslips] = useState<any[]>([]);
  const [selectedWs, setSelectedWs] = useState<number[]>([]);
  const [contractorId, setContractorId] = useState("");
  const [contractId, setContractId] = useState("");
  const [depotId, setDepotId] = useState("");
  const [billFrom, setBillFrom] = useState(localDate());
  const [billTo, setBillTo] = useState(localDate());
  const [gstPct, setGstPct] = useState("");
  const [tdsPct, setTdsPct] = useState("");
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const load = async () => {
    const [b, w] = await Promise.all([apiFetch<any[]>(`/api/v1/bills?limit=200&offset=${page * 200}`), apiFetch<any[]>(`/api/v1/workslips?status=APPROVED&limit=1000&search=${encodeURIComponent(workslipSearch)}`)]);
    setBills(b);
    setWorkslips(w);
  };
  useEffect(() => {
    load();
  }, [page, workslipSearch]);

  const generateBill = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr("");
    try {
      const today = localDate();
      const b = await apiFetch<any>("/api/v1/bills/generate", {
        method: "POST",
        body: JSON.stringify({
          bill_date: today,
          contractor_id: Number(contractorId),
          contract_id: Number(contractId),
          depot_id: Number(depotId),
          billing_period_from: billFrom,
          billing_period_to: billTo,
          workslip_ids: selectedWs,
          gst_percent: gstPct === "" ? undefined : gstPct,
          tds_percent: tdsPct === "" ? undefined : tdsPct,
        }),
      });
      setMsg(`Generated Bill ${b.bill_number} — Net Payable ₹${b.net_payable_amount}`);
      setSelectedWs([]);
      load();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const transitionBill = async (id: number, status: string) => {
    setErr("");
    try {
      await apiFetch(`/api/v1/bills/${id}/status`, { method: "POST", body: JSON.stringify({ status }) });
      setMsg(`Bill status updated to ${status}`);
      load();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const recordPayment = async (b: any) => {
    const remaining = subtractMoney(b.net_payable_amount, b.paid_amount);
    const amount = window.prompt(`Enter payment amount (INR) for ${b.bill_number} (Remaining: ₹${remaining}):`, remaining);
    if (!amount) return;
    const ref = window.prompt("Enter payment reference / UTR number:");
    if (!ref) return;
    setErr("");
    try {
      await apiFetch(`/api/v1/bills/${b.id}/payments`, {
        method: "POST",
        body: JSON.stringify({
          payment_date: localDate(),
          amount,
          payment_reference: ref,
          payment_mode: "NEFT/RTGS",
        }),
      });
      setMsg(`Recorded payment of ₹${amount} on ${b.bill_number}`);
      load();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  return (
    <div className="space-y-5">
      {msg && <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-sm text-emerald-800">{msg}</div>}
      {err && <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-sm text-red-700">{err}</div>}
      <SafeForm onSubmit={generateBill} className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
        <h3 className="text-sm font-bold text-slate-800">Generate Contractor Bill from Approved Unbilled Workslips</h3>
        <div className="grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-5 gap-3">
          <select required value={contractorId} onChange={(e) => setContractorId(e.target.value)} className="h-10 px-2 rounded-lg border text-sm bg-white">
            <option value="">Contractor</option>
            {masters.contractors.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
          <select required value={contractId} onChange={(e) => setContractId(e.target.value)} className="h-10 px-2 rounded-lg border text-sm bg-white">
            <option value="">Contract</option>
            {masters.contracts.map((c) => <option key={c.id} value={c.id}>{c.contract_number}</option>)}
          </select>
          <select required value={depotId} onChange={(e) => setDepotId(e.target.value)} className="h-10 px-2 rounded-lg border text-sm bg-white">
            <option value="">Depot</option>
            {masters.depots.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select>
          <input type="number" step="0.01" value={gstPct} onChange={(e) => setGstPct(e.target.value)} placeholder="GST % (contract default)" className="h-10 px-2 rounded-lg border text-sm" />
          <input type="number" step="0.01" value={tdsPct} onChange={(e) => setTdsPct(e.target.value)} placeholder="TDS % (contract default)" className="h-10 px-2 rounded-lg border text-sm" />
        </div>
        <div className="flex flex-wrap gap-2">
          <label>Billing period from <input type="date" required value={billFrom} onChange={(e) => setBillFrom(e.target.value)} className="h-10 px-2 rounded border" /></label>
          <label>to <input type="date" required value={billTo} onChange={(e) => setBillTo(e.target.value)} className="h-10 px-2 rounded border" /></label>
        </div>
        <label className="text-xs">Find approved workslip<input value={workslipSearch} onChange={(e) => setWorkslipSearch(e.target.value)} placeholder="Workslip number" className="h-10 px-2 rounded border ml-2" /></label>
        <div className="flex flex-wrap gap-2">
          {workslips.map((w) => (
            <label key={w.id} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border text-xs cursor-pointer bg-slate-50">
              <input
                type="checkbox"
                checked={selectedWs.includes(w.id)}
                onChange={(e) => setSelectedWs(e.target.checked ? [...selectedWs, w.id] : selectedWs.filter((x) => x !== w.id))}
              />
              {w.workslip_number} (₹{w.total_amount})
            </label>
          ))}
        </div>
        <button type="submit" disabled={selectedWs.length === 0} className="touch-btn bg-fci-700 text-white text-sm disabled:opacity-50">Generate Bill</button>
      </SafeForm>

      <div className="bg-white rounded-xl border border-slate-200 p-4 overflow-x-auto">
        <table className="w-full text-xs border-collapse">
          <thead>
            <tr className="bg-slate-100 text-left">
              <th className="p-2 border">Bill No</th>
              <th className="p-2 border">Date</th>
              <th className="p-2 border">Contractor</th>
              <th className="p-2 border">Gross</th>
              <th className="p-2 border">GST / TDS</th>
              <th className="p-2 border">Net Payable</th>
              <th className="p-2 border">Paid</th>
              <th className="p-2 border">Status</th>
              <th className="p-2 border">Actions &amp; Exports</th>
            </tr>
          </thead>
          <tbody>
            {bills.map((b) => (
              <tr key={b.id}>
                <td className="p-2 border font-semibold">{b.bill_number}</td>
                <td className="p-2 border">{b.bill_date}</td>
                <td className="p-2 border">{b.contractor_name}</td>
                <td className="p-2 border">₹{b.gross_amount}</td>
                <td className="p-2 border">+₹{b.gst_amount} / -₹{b.tds_amount}</td>
                <td className="p-2 border font-bold">₹{b.net_payable_amount}</td>
                <td className="p-2 border">₹{b.paid_amount}</td>
                <td className="p-2 border">{b.status}</td>
                <td className="p-2 border flex flex-wrap gap-1.5">
                  {b.status === "DRAFT" && (
                    <button onClick={() => transitionBill(b.id, "APPROVED")} className="px-2 py-1 rounded bg-emerald-700 text-white">Approve</button>
                  )}
                  {(b.status === "APPROVED" || b.status === "SUBMITTED_FOR_PAYMENT" || b.status === "PARTIALLY_PAID") && (
                    <button onClick={() => recordPayment(b)} className="px-2 py-1 rounded bg-sky-700 text-white">Pay</button>
                  )}
                  <button onClick={() => downloadFile(`/api/v1/bills/${b.id}/export/pdf`, `${b.bill_number}.pdf`)} className="px-2 py-1 rounded bg-slate-800 text-white">PDF</button>
                  <button onClick={() => downloadFile(`/api/v1/bills/${b.id}/export/excel`, `${b.bill_number}.xlsx`)} className="px-2 py-1 rounded bg-slate-200 text-slate-800">Excel</button>
                  <button onClick={() => window.print()} className="px-2 py-1 rounded border"><Printer className="w-3 h-3" /></button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="flex gap-3 mt-3 items-center no-print"><button disabled={page === 0} onClick={() => setPage((value) => value - 1)} className="px-3 py-2 border rounded disabled:opacity-40">Previous bills</button><span>Page {page + 1}</span><button disabled={bills.length < 200} onClick={() => setPage((value) => value + 1)} className="px-3 py-2 border rounded disabled:opacity-40">More bills</button></div>
      </div>
    </div>
  );
};

export const ContractRatePage: React.FC<{ masters: MasterBundle; onRefreshMasters: () => void }> = ({ masters, onRefreshMasters }) => {
  const [selectedContractId, setSelectedContractId] = useState<string>("");
  const [rates, setRates] = useState<any[]>([]);
  const [contractStart, setContractStart] = useState(localDate());
  const [contractEnd, setContractEnd] = useState("");
  const [rateStart, setRateStart] = useState(localDate());
  const [rateEnd, setRateEnd] = useState("");
  const [contractNo, setContractNo] = useState("");
  const [contractorId, setContractorId] = useState("");
  const [actId, setActId] = useState("");
  const [schedItem, setSchedItem] = useState("");
  const [desc, setDesc] = useState("");
  const [unit, setUnit] = useState("PER_100_BAGS");
  const [rateMode, setRateMode] = useState("FIXED");
  const [baseRate, setBaseRate] = useState("");
  const [sorPct, setSorPct] = useState("0");
  const [msg, setMsg] = useState("");

  const loadRates = async (cid: string) => {
    if (!cid) return;
    setRates(await apiFetch<any[]>(`/api/v1/contracts/${cid}/rates`));
  };

  useEffect(() => {
    if (selectedContractId) loadRates(selectedContractId);
  }, [selectedContractId]);

  const createContract = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch("/api/v1/contracts", {
      method: "POST",
      body: JSON.stringify({
        contract_number: contractNo,
        contractor_id: Number(contractorId),
        commencement_date: contractStart,
        expiry_date: contractEnd,
      }),
    });
    setContractNo("");
    setMsg("Contract created.");
    onRefreshMasters();
  };

  const addRate = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch("/api/v1/contracts/rates", {
      method: "POST",
      body: JSON.stringify({
        contract_id: Number(selectedContractId),
        activity_type_id: Number(actId),
        schedule_item_number: schedItem,
        description: desc,
        unit_of_measurement: unit,
        rate_mode: rateMode,
        base_rate: baseRate,
        sor_percent_adjustment: sorPct,
        effective_from: rateStart,
        effective_to: rateEnd || undefined,
        is_billable: true,
      }),
    });
    setSchedItem("");
    setDesc("");
    setBaseRate("");
    setMsg("Contract rate configured.");
    loadRates(selectedContractId);
  };

  return (
    <div className="space-y-5">
      {msg && <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-sm text-emerald-800">{msg}</div>}
      <SafeForm onSubmit={createContract} className="bg-white rounded-xl border border-slate-200 p-4 flex flex-wrap gap-3 items-end">
        <input required value={contractNo} onChange={(e) => setContractNo(e.target.value)} placeholder="Contract Reference Number" className="h-10 px-3 rounded-lg border text-sm" />
        <select required value={contractorId} onChange={(e) => setContractorId(e.target.value)} className="h-10 px-3 rounded-lg border text-sm bg-white">
          <option value="">Contractor</option>
          {masters.contractors.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
        <label className="text-xs">Commencement date<input type="date" required value={contractStart} onChange={(e) => setContractStart(e.target.value)} className="block h-10 px-2 rounded border" /></label>
        <label className="text-xs">Expiry date<input type="date" required value={contractEnd} onChange={(e) => setContractEnd(e.target.value)} className="block h-10 px-2 rounded border" /></label>
        <button type="submit" className="h-10 px-4 rounded-lg bg-fci-700 text-white text-sm font-medium">Add Contract</button>
      </SafeForm>

      <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
        <div className="flex items-center gap-3">
          <h3 className="text-sm font-bold text-slate-800">Configure Contractual Rate Schedule</h3>
          <select value={selectedContractId} onChange={(e) => setSelectedContractId(e.target.value)} className="h-10 px-3 rounded-lg border text-sm bg-white">
            <option value="">Select Contract</option>
            {masters.contracts.map((c) => <option key={c.id} value={c.id}>{c.contract_number}</option>)}
          </select>
        </div>

        {selectedContractId && (
          <>
            <SafeForm onSubmit={addRate} className="grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-7 gap-2">
              <select required value={actId} onChange={(e) => setActId(e.target.value)} className="h-10 px-2 rounded-lg border text-xs bg-white">
                <option value="">Activity</option>
                {masters.activityTypes.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
              </select>
              <label className="text-xs">Rate effective from<input type="date" required value={rateStart} onChange={(e) => setRateStart(e.target.value)} className="block h-10 px-2 rounded border" /></label>
              <label className="text-xs">Effective to (optional)<input type="date" value={rateEnd} onChange={(e) => setRateEnd(e.target.value)} className="block h-10 px-2 rounded border" /></label>
              <input required value={schedItem} onChange={(e) => setSchedItem(e.target.value)} placeholder="Sch. Item #" className="h-10 px-2 rounded-lg border text-xs" />
              <input required value={desc} onChange={(e) => setDesc(e.target.value)} placeholder="Description" className="h-10 px-2 rounded-lg border text-xs" />
              <select value={unit} onChange={(e) => setUnit(e.target.value)} className="h-10 px-2 rounded-lg border text-xs bg-white">
                {["PER_BAG", "PER_100_BAGS", "PER_1000_BAGS", "PER_QUINTAL", "PER_MT", "PER_10_MT", "PER_TRUCK", "PER_TRIP", "PER_MT_KM", "PER_WAGON"].map((u) => <option key={u} value={u}>{u}</option>)}
              </select>
              <select value={rateMode} onChange={(e) => setRateMode(e.target.value)} className="h-10 px-2 rounded-lg border text-xs bg-white">
                <option value="FIXED">Fixed Rate</option>
                <option value="SOR_PERCENT">SOR +/- %</option>
                <option value="SOR_OF_PERCENT">Percentage of SOR</option>
              </select>
              <input required type="number" step="0.0001" value={baseRate} onChange={(e) => setBaseRate(e.target.value)} placeholder="Base Rate (INR)" className="h-10 px-2 rounded-lg border text-xs" />
              <div className="flex gap-1">
                <input type="number" step="0.01" value={sorPct} onChange={(e) => setSorPct(e.target.value)} placeholder="SOR %" className="h-10 px-2 rounded-lg border text-xs w-16" />
                <button type="submit" className="flex-1 h-10 rounded-lg bg-slate-800 text-white text-xs font-medium">Save</button>
              </div>
            </SafeForm>

            <div className="overflow-x-auto"><table className="w-full text-xs border-collapse">
              <thead>
                <tr className="bg-slate-100 text-left">
                  <th className="p-2 border">Sch. Item</th>
                  <th className="p-2 border">Activity</th>
                  <th className="p-2 border">Unit</th>
                  <th className="p-2 border">Base Rate</th>
                  <th className="p-2 border">SOR %</th>
                  <th className="p-2 border">Effective Rate</th>
                  <th className="p-2 border">Effective From</th>
                </tr>
              </thead>
              <tbody>
                {rates.map((r) => (
                  <tr key={r.id}>
                    <td className="p-2 border font-semibold">{r.schedule_item_number}</td>
                    <td className="p-2 border">{r.activity_name}</td>
                    <td className="p-2 border">{r.unit_of_measurement}</td>
                    <td className="p-2 border">₹{r.base_rate}</td>
                    <td className="p-2 border">{r.sor_percent_adjustment}%</td>
                    <td className="p-2 border font-bold">₹{r.effective_rate}</td>
                    <td className="p-2 border">{r.effective_from}</td>
                  </tr>
                ))}
              </tbody>
            </table></div>
          </>
        )}
      </div>
    </div>
  );
};
