import { useEffect, useRef, useState, type FormEvent } from "react";
import { apiFetch } from "../services/api";
import type { MasterBundle } from "../types";

const work = [
  ["PILLING", "Pilling"],
  ["DE_PILLING", "De-pilling"],
  ["DIRECT_WAGON_TO_TRUCK", "Direct wagon-to-truck loading"],
] as const;
const wagonWork = new Set(["DIRECT_TRUCK_TO_WAGON", "PLATFORM_TO_WAGON", "WAGON_LOADING"]);
const field = "block w-full h-11 px-2 rounded-lg border border-slate-300 bg-white text-sm";

type Props = {
  kind?: "RECEIPT" | "ISSUE";
  operation: { id: number; contractor_id: number; depot_id: number; is_locked: boolean };
  wagons: Array<{ id: number; wagon_number: string; expected_bags?: number; expected_weight_mt?: string; balance_bags?: number }>;
  gangs: Array<{ id: number; gang_code: string; gang_name: string; contractor_id: number; assigned_depot_id?: number | null; availability_status: string }>;
  trucks: Array<{ id: number; registration_number: string; contractor_id: number; status: string }>;
  activities: MasterBundle["activityTypes"];
  onAssigned: () => Promise<void>;
};

export function ReceiptWagonAssignment({ kind = "RECEIPT", operation, wagons, gangs, trucks, activities, onAssigned }: Props) {
  const [wagon, setWagon] = useState("");
  const [gang, setGang] = useState("");
  const [workCode, setWorkCode] = useState("");
  const [truck, setTruck] = useState("");
  const [bags, setBags] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const inFlight = useRef(false);
  const mounted = useRef(true);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  const issue = kind === "ISSUE";
  const heading = issue ? "Assign truck and gang" : "Assign gang to receipt wagon";
  const requiresTruck = issue || workCode === "DIRECT_WAGON_TO_TRUCK";
  const requiresWagon = !issue || wagonWork.has(workCode);
  const workOptions = issue ? activities.filter((a) => a.category === "ISSUE" || a.category === "BOTH")
    .map((a) => [a.code, a.name] as const) : work.filter(([code]) => activities.some((a) => a.code === code));
  const options = gangs.filter((g) => g.contractor_id === operation.contractor_id &&
    (g.assigned_depot_id == null || g.assigned_depot_id === operation.depot_id) && g.availability_status !== "INACTIVE");
  const truckOptions = trucks.filter((t) => t.contractor_id === operation.contractor_id && t.status !== "UNAVAILABLE");
  const blocked = operation.is_locked ? `This ${issue ? "issue" : "receipt"} is locked.`
    : !options.length ? "Add an active gang for this contractor and depot first."
    : issue && !truckOptions.length ? "Add or import an active truck for this contractor first."
    : !issue && !wagons.length ? "Add or import a wagon first." : "";
  const canAssign = !blocked;
  const selectedWagon = wagons.find((w) => String(w.id) === wagon);
  const wagonLabel = (w: Props["wagons"][number]) => `${w.wagon_number}${w.expected_bags != null ? ` · ${w.expected_bags} bags` : ""}${w.expected_weight_mt != null ? ` · ${w.expected_weight_mt} MT` : ""}`;
  function chooseWagon(id: string) {
    setWagon(id);
    if (!issue) {
      const selected = wagons.find((w) => String(w.id) === id);
      setBags(selected?.expected_bags ? String(selected.expected_bags) : "");
    }
  }

  async function assign(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (inFlight.current || !canAssign) return;
    setNotice("");
    setError("");
    const activity = activities.find((a) => a.code === workCode && (a.category === kind || a.category === "BOTH"));
    const planned = Number(bags);
    if (!activity || ((requiresWagon || wagon) && !wagons.some((w) => String(w.id) === wagon))
        || !options.some((g) => String(g.id) === gang) || (requiresTruck && !truckOptions.some((t) => String(t.id) === truck))
        || !Number.isSafeInteger(planned) || planned < 1 || planned > 2147483647) {
      setError(issue ? "Select the truck, gang and work, and enter planned bags. Wagon loading also requires a wagon."
        : "Select the wagon, gang and work, and enter planned bags. Direct loading also requires a truck.");
      return;
    }
    inFlight.current = true;
    setBusy(true);
    try {
      await apiFetch(`/api/v1/operations/${operation.id}/${issue ? "issue-truck" : "receipt-wagon"}-assignments`, {
        method: "POST", body: JSON.stringify({ wagon_id: wagon ? Number(wagon) : null, gang_id: Number(gang),
          activity_type_id: activity.id, truck_id: requiresTruck ? Number(truck) : null, planned_bags: planned }),
      });
      if (!mounted.current) return;
      setBags("");
      setNotice("Assignment saved in the Live Monitor. Record actual bags separately after the work.");
      try { await onAssigned(); } catch { if (mounted.current) setError("Assignment saved. Reopen this operation to refresh the Live Monitor."); }
    } catch (err) {
      if (mounted.current) setError(err instanceof Error ? err.message : "Could not save the assignment.");
    } finally {
      inFlight.current = false;
      if (mounted.current) setBusy(false);
    }
  }

  return (
    <form onSubmit={assign} className="space-y-3" aria-label={heading}>
      <h5 className="text-sm font-semibold text-slate-900">{heading}</h5>
      <p className="text-xs text-slate-600">{issue ? "One truck and gang per assignment." : "One wagon and gang per assignment."} Planned bags do not change stock.</p>
      {blocked && <p role="status" className="text-sm text-amber-800">{blocked}</p>}
      <fieldset className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 disabled:opacity-60" disabled={!canAssign || busy}>
        {issue && <label className="text-xs font-medium">Truck<select className={field} value={truck} required onChange={(e) => setTruck(e.target.value)}>
          <option value="">Select truck</option>{truckOptions.map((t) => <option key={t.id} value={t.id}>{t.registration_number}</option>)}
        </select></label>}
        {!issue && <label className="text-xs font-medium">Wagon<select className={field} value={wagon} required onChange={(e) => chooseWagon(e.target.value)}>
          <option value="">Select wagon</option>{wagons.map((w) => <option key={w.id} value={w.id}>{wagonLabel(w)}</option>)}
        </select></label>}
        <label className="text-xs font-medium">Gang<select className={field} value={gang} required onChange={(e) => setGang(e.target.value)}>
          <option value="">Select gang</option>{options.map((g) => <option key={g.id} value={g.id}>{g.gang_code} – {g.gang_name}</option>)}
        </select></label>
        <label className="text-xs font-medium">Work<select className={field} value={workCode} required onChange={(e) => { setWorkCode(e.target.value); if (!issue) setTruck(""); }}>
          <option value="">Select work</option>{workOptions.map(([code, label]) =>
            <option key={code} value={code}>{label}</option>)}
        </select></label>
        {issue && (wagons.length > 0 || requiresWagon) && <label className="text-xs font-medium">{requiresWagon ? "Wagon" : "Wagon (optional)"}
          <select className={field} value={wagon} required={requiresWagon} onChange={(e) => setWagon(e.target.value)}>
            <option value="">{wagons.length ? "Select wagon" : "Add or import a wagon first"}</option>
            {wagons.map((w) => <option key={w.id} value={w.id}>{wagonLabel(w)}</option>)}
          </select></label>}
        {!issue && requiresTruck && <label className="text-xs font-medium">Truck for direct loading<select className={field} value={truck} required onChange={(e) => setTruck(e.target.value)}>
          <option value="">{truckOptions.length ? "Select truck" : "No truck for this contractor"}</option>
          {truckOptions.map((t) => <option key={t.id} value={t.id}>{t.registration_number}</option>)}
        </select></label>}
        <label className="text-xs font-medium">Planned bags<input className={field} type="number" inputMode="numeric" min="1" max="2147483647" step="1" required value={bags} onChange={(e) => setBags(e.target.value)} /></label>
        <button type="submit" className="touch-btn bg-fci-700 text-white text-sm self-end">{busy ? "Assigning…" : issue ? "Assign Truck and Gang" : "Assign Gang"}</button>
      </fieldset>
      {!issue && selectedWagon && <p role="status" className="text-sm text-slate-600">
        {wagonLabel(selectedWagon)}{selectedWagon.balance_bags != null ? ` · ${selectedWagon.balance_bags} balance bags` : ""}. Adjust planned bags for a partial gang or truck assignment.
      </p>}
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      {notice && <p role="status" className="text-sm text-emerald-800">{notice}</p>}
    </form>
  );
}
