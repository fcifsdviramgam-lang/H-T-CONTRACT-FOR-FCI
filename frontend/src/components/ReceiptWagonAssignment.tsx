import { useEffect, useRef, useState, type FormEvent } from "react";
import { apiFetch } from "../services/api";
import type { MasterBundle } from "../types";

const work = [
  ["PILLING", "Pilling"],
  ["DE_PILLING", "De-pilling"],
  ["DIRECT_WAGON_TO_TRUCK", "Direct wagon-to-truck loading"],
] as const;
const field = "block w-full h-11 px-2 rounded-lg border border-slate-300 bg-white text-sm";

type Props = {
  operation: { id: number; contractor_id: number; depot_id: number; is_locked: boolean };
  wagons: Array<{ id: number; wagon_number: string }>;
  gangs: Array<{ id: number; gang_code: string; gang_name: string; contractor_id: number; assigned_depot_id?: number | null; availability_status: string }>;
  trucks: Array<{ id: number; registration_number: string; contractor_id: number; status: string }>;
  activities: MasterBundle["activityTypes"];
  onAssigned: () => Promise<void>;
};

export function ReceiptWagonAssignment({ operation, wagons, gangs, trucks, activities, onAssigned }: Props) {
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
  const direct = workCode === "DIRECT_WAGON_TO_TRUCK";
  const options = gangs.filter((g) => g.contractor_id === operation.contractor_id &&
    (g.assigned_depot_id == null || g.assigned_depot_id === operation.depot_id) && g.availability_status !== "INACTIVE");
  const truckOptions = trucks.filter((t) => t.contractor_id === operation.contractor_id && t.status !== "UNAVAILABLE");
  const canAssign = !operation.is_locked && !!wagons.length && !!options.length;

  async function assign(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (inFlight.current || !canAssign) return;
    setNotice("");
    setError("");
    const activity = activities.find((a) => a.code === workCode && (a.category === "RECEIPT" || a.category === "BOTH"));
    const planned = Number(bags);
    if (!activity || !wagons.some((w) => String(w.id) === wagon) || !options.some((g) => String(g.id) === gang) ||
        (direct && !truckOptions.some((t) => String(t.id) === truck)) || !Number.isSafeInteger(planned) || planned < 1) {
      setError("Select the wagon, gang and work, and enter planned bags. Direct loading also requires a truck.");
      return;
    }
    inFlight.current = true;
    setBusy(true);
    try {
      await apiFetch(`/api/v1/operations/${operation.id}/receipt-wagon-assignments`, {
        method: "POST", body: JSON.stringify({ wagon_id: Number(wagon), gang_id: Number(gang),
          activity_type_id: activity.id, truck_id: direct ? Number(truck) : null, planned_bags: planned }),
      });
      if (!mounted.current) return;
      setBags("");
      setNotice("Assignment saved in the Live Monitor. Record actual bags separately after the work.");
      try { await onAssigned(); } catch { if (mounted.current) setError("Assignment saved. Reopen this receipt to refresh the Live Monitor."); }
    } catch (err) {
      if (mounted.current) setError(err instanceof Error ? err.message : "Could not save the assignment.");
    } finally {
      inFlight.current = false;
      if (mounted.current) setBusy(false);
    }
  }

  return (
    <form onSubmit={assign} className="space-y-3" aria-label="Assign gang to receipt wagon">
      <h5 className="text-sm font-semibold text-slate-900">Assign gang to receipt wagon</h5>
      <p className="text-xs text-slate-600">One wagon and gang per assignment. Planned bags do not add to stock.</p>
      {!canAssign && <p role="status" className="text-sm text-amber-800">
        {operation.is_locked ? "This receipt is locked." : !wagons.length ? "Add or import a wagon first." : "Add an active gang for this contractor and depot first."}
      </p>}
      <fieldset className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 disabled:opacity-60" disabled={!canAssign || busy}>
        <label className="text-xs font-medium">Wagon<select className={field} value={wagon} required onChange={(e) => setWagon(e.target.value)}>
          <option value="">Select wagon</option>{wagons.map((w) => <option key={w.id} value={w.id}>{w.wagon_number}</option>)}
        </select></label>
        <label className="text-xs font-medium">Gang<select className={field} value={gang} required onChange={(e) => setGang(e.target.value)}>
          <option value="">Select gang</option>{options.map((g) => <option key={g.id} value={g.id}>{g.gang_code} – {g.gang_name}</option>)}
        </select></label>
        <label className="text-xs font-medium">Work<select className={field} value={workCode} required onChange={(e) => { setWorkCode(e.target.value); setTruck(""); }}>
          <option value="">Select work</option>{work.filter(([code]) => activities.some((a) => a.code === code)).map(([code, label]) =>
            <option key={code} value={code}>{label}</option>)}
        </select></label>
        {direct && <label className="text-xs font-medium">Truck for direct loading<select className={field} value={truck} required onChange={(e) => setTruck(e.target.value)}>
          <option value="">{truckOptions.length ? "Select truck" : "No truck for this contractor"}</option>
          {truckOptions.map((t) => <option key={t.id} value={t.id}>{t.registration_number}</option>)}
        </select></label>}
        <label className="text-xs font-medium">Planned bags<input className={field} type="number" inputMode="numeric" min="1" max="2147483647" step="1" required value={bags} onChange={(e) => setBags(e.target.value)} /></label>
        <button type="submit" className="touch-btn bg-fci-700 text-white text-sm self-end">{busy ? "Assigning…" : "Assign Gang"}</button>
      </fieldset>
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      {notice && <p role="status" className="text-sm text-emerald-800">{notice}</p>}
    </form>
  );
}
