import { useEffect, useState } from "react";
import { apiFetch } from "../services/api";
import { assignLegacyOfflineItem, getLegacyOfflineQueue } from "../services/offlineQueue";
import type { AuthUser } from "../types";

export function LegacyOfflineReview({ onChanged, onClose }: { onChanged: () => void; onClose: () => void }) {
  const [users, setUsers] = useState<AuthUser[]>([]);
  const [drafts, setDrafts] = useState(getLegacyOfflineQueue);
  const [owners, setOwners] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  useEffect(() => { void apiFetch<AuthUser[]>("/api/v1/users").then(setUsers).catch((err) => setError(err.message)); }, []);
  function assign(id: string) {
    const owner = users.find((user) => String(user.id) === owners[id]);
    if (!owner) { setError("Choose the account that originally created this draft."); return; }
    try {
      assignLegacyOfflineItem(id, String(owner.id)); setDrafts(getLegacyOfflineQueue()); onChanged();
      setNotice(`Draft assigned to ${owner.username}. That account must sign in to sync it.`); setError("");
    } catch (err) { setError(err instanceof Error ? err.message : "Could not assign this draft."); }
  }
  return <section aria-label="Review older offline drafts" className="mb-5 rounded-xl border border-amber-300 bg-white p-4 space-y-3">
    <h2 className="font-bold">Review older offline drafts</h2>
    <p className="text-sm text-slate-700">Check the movement's saved transactions before assigning a draft: its original online request may already have succeeded. Choose the original account only after checking the work record. This step does not post work or change stock.</p>
    {drafts.map((draft) => <div key={draft.id} className="rounded-lg border p-3 space-y-2 text-sm">
      <p className="font-semibold">{draft.label}</p><p>Movement #{String(draft.payload.operation_id ?? "—")} · {String(draft.payload.actual_bags ?? "—")} bags · {draft.createdAt}</p>
      <label>Original account<select aria-label={`Original account for ${draft.id}`} value={owners[draft.id] || ""} className="ml-2 rounded-lg border p-2"
        onChange={(event) => setOwners({ ...owners, [draft.id]: event.target.value })}>
        <option value="">Select original account</option>{users.map((user) => <option key={user.id} value={user.id}>{user.username} · {user.full_name}</option>)}
      </select></label>
      <button type="button" className="touch-btn border text-sm ml-2" onClick={() => assign(draft.id)}>Assign draft owner</button>
    </div>)}
    {!drafts.length && <p className="text-sm">All older drafts have been reviewed.</p>}
    {error && <p role="alert" className="text-sm text-red-700">{error}</p>}{notice && <p role="status" className="text-sm text-emerald-800">{notice}</p>}
    <button type="button" className="touch-btn border text-sm" onClick={onClose}>Close draft review</button>
  </section>;
}
