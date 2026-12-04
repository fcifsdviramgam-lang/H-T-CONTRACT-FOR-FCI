import React, { useCallback, useEffect, useRef, useState } from "react";
import { apiFetch, getToken, setToken, syncOfflineQueue } from "./services/api";
import { getLegacyOfflineQueue, getOfflineQueue } from "./services/offlineQueue";
import { LegacyOfflineReview } from "./components/LegacyOfflineReview";
import { AuthUser, Language, MasterBundle } from "./types";
import { Layout } from "./components/Layout";
import { LoginPage } from "./pages/LoginPage";
import { DashboardPage } from "./pages/DashboardPage";
import { OperationsPage } from "./pages/OperationsPage";
import { DailyIssuePage } from "./pages/DailyIssuePage";
import { LabourManagementPage, TruckManagementPage } from "./pages/LabourTruckPage";
import { WorkslipManagementPage, BillManagementPage, ContractRatePage } from "./pages/AdminBillingPage";
import { UserManagementPage, ReportsMISPage, AuditTrailPage, SettingsPage } from "./pages/AdminGovernancePage";

const EMPTY_MASTERS: MasterBundle = {
  depots: [],
  sidings: [],
  godowns: [],
  commodities: [],
  contractors: [],
  contracts: [],
  activityTypes: [],
};

export default function App() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [checkingAuth, setCheckingAuth] = useState(true);
  const [authError, setAuthError] = useState("");
  const [authAttempt, setAuthAttempt] = useState(0);
  const [activeTab, setActiveTab] = useState("dashboard");
  const [lang, setLang] = useState<Language>("en");
  const [masters, setMasters] = useState<MasterBundle>(EMPTY_MASTERS);
  const [offlineCount, setOfflineCount] = useState(0);
  const [legacyOfflineCount, setLegacyOfflineCount] = useState(getLegacyOfflineQueue().length);
  const [reviewLegacy, setReviewLegacy] = useState(false);
  const userId = useRef<number | null>(null);
  userId.current = user?.id ?? null;
  const [curPwd, setCurPwd] = useState("");
  const [newPwd, setNewPwd] = useState("");
  const [pwdErr, setPwdErr] = useState("");
  const [accessError, setAccessError] = useState("");
  const [refreshingAccess, setRefreshingAccess] = useState(false);
  const [accessVersion, setAccessVersion] = useState(0);

  const mastersRequest = useRef(0);
  const loadMasters = useCallback(async () => {
    const request = ++mastersRequest.current;
    const token = getToken();
    const fresh = { cache: "no-store" } as const;
    const [depots, sidings, godowns, commodities, contractors, contracts, activityTypes] = await Promise.all([
      apiFetch<any[]>("/api/v1/masters/depots", fresh),
      apiFetch<any[]>("/api/v1/masters/sidings", fresh),
      apiFetch<any[]>("/api/v1/masters/godowns", fresh),
      apiFetch<any[]>("/api/v1/masters/commodities", fresh),
      apiFetch<any[]>("/api/v1/masters/contractors", fresh),
      apiFetch<any[]>("/api/v1/contracts", fresh),
      apiFetch<any[]>("/api/v1/masters/activity-types", fresh),
    ]);
    if (request === mastersRequest.current && token && getToken() === token) {
      setMasters({ depots, sidings, godowns, commodities, contractors, contracts, activityTypes });
    }
  }, []);

  useEffect(() => {
    const sessionToken = getToken();
    if (!sessionToken) {
      setCheckingAuth(false);
      return;
    }
    setCheckingAuth(true); setAuthError("");
    let active = true;
    apiFetch<AuthUser>("/api/v1/auth/me")
      .then(async (u) => {
        if (!active || getToken() !== sessionToken) return;
        setUser(u);
        setOfflineCount(getOfflineQueue(String(u.id)).length);
        try { await loadMasters(); }
        catch { if (active && getToken() === sessionToken) setAccessError("Signed in, but Master data could not be loaded. Select Refresh access to try again."); }
      })
      .catch((error) => {
        if (!active || getToken() !== sessionToken) return;
        if (error?.status === 401) setToken(null);
        setAuthError(error instanceof Error ? error.message : "Could not check your saved session.");
      })
      .finally(() => { if (active) setCheckingAuth(false); });
    return () => { active = false; };
  }, [authAttempt, loadMasters]);

  const handleLogin = async (u: AuthUser) => {
    const token = getToken();
    setUser(u);
    setOfflineCount(getOfflineQueue(String(u.id)).length);
    setAuthError(""); setAccessError("");
    try { await loadMasters(); }
    catch { if (getToken() === token) setAccessError("Signed in, but Master data could not be loaded. Select Refresh access to try again."); }
  };

  const handleLogout = () => {
    setToken(null);
    setUser(null);
    setMasters(EMPTY_MASTERS);
    setActiveTab("dashboard");
    setAccessError("");
    setAuthError("");
    setOfflineCount(0); setReviewLegacy(false);
  };

  const handleRefreshAccess = async () => {
    if (refreshingAccess) return;
    setRefreshingAccess(true);
    setAccessError("");
    const token = getToken();
    try {
      const freshUser = await apiFetch<AuthUser>("/api/v1/auth/me", { cache: "no-store" });
      await loadMasters();
      if (!token || getToken() !== token) return;
      setUser(freshUser);
      setAccessVersion((value) => value + 1);
      setActiveTab((tab) => freshUser.role === "ADMIN" || tab === "dashboard" || freshUser.module_permissions.includes(tab) ? tab : "dashboard");
    } catch (error) {
      if (getToken() === token) setAccessError(error instanceof Error ? error.message : "Could not refresh access. Try again.");
    } finally {
      setRefreshingAccess(false);
    }
  };

  const handleForcedPasswordChange = async (e: React.FormEvent) => {
    e.preventDefault();
    setPwdErr("");
    try {
      await apiFetch("/api/v1/auth/change-password", {
        method: "POST",
        body: JSON.stringify({ current_password: curPwd, new_password: newPwd }),
      });
      setCurPwd("");
      setNewPwd("");
      setUser((prev) => (prev ? { ...prev, must_change_password: false } : null));
    } catch (err: any) {
      setPwdErr(err.message);
    }
  };

  const handleSyncOffline = async () => {
    const token = getToken();
    const res = await syncOfflineQueue();
    if (token !== getToken()) return;
    setOfflineCount(getOfflineQueue(String(user?.id)).length);
    if (res.conflicts.length > 0) {
      alert(`Synced ${res.synced} item(s). Conflicts:\n${res.conflicts.join("\n")}`);
    } else {
      alert(`Successfully synced ${res.synced} offline item(s).`);
    }
  };

  if (checkingAuth) {
    return <div className="min-h-screen flex items-center justify-center text-sm text-slate-500">Loading H&amp;T Contract of FCI...</div>;
  }

  if (!user) {
    if (authError && getToken()) return <div className="min-h-screen flex items-center justify-center bg-slate-100 p-4">
      <section className="max-w-md rounded-xl border bg-white p-6 space-y-3">
        <h1 className="font-bold">Could not check your saved session</h1><p role="alert" className="text-sm text-red-700">{authError}</p>
        <button type="button" className="touch-btn bg-fci-700 text-white text-sm" onClick={() => setAuthAttempt((value) => value + 1)}>Retry saved session</button>
        <button type="button" className="touch-btn border text-sm ml-2" onClick={handleLogout}>Sign in again</button>
      </section>
    </div>;
    return <>{authError && <p role="alert" className="p-3 text-sm text-red-700">{authError}</p>}<LoginPage onLoginSuccess={handleLogin} /></>;
  }

  if (user.must_change_password) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-100 p-4">
        <form onSubmit={handleForcedPasswordChange} className="w-full max-w-md bg-white rounded-2xl border border-slate-200 p-6 space-y-4">
          <h2 className="text-lg font-bold text-slate-900">Change Temporary Password</h2>
          <p className="text-xs text-slate-600">For security, please set a new password (minimum 8 characters) before continuing.</p>
          {pwdErr && <div className="p-2.5 rounded-lg bg-red-50 border border-red-200 text-xs text-red-700">{pwdErr}</div>}
          <input required type="password" value={curPwd} onChange={(e) => setCurPwd(e.target.value)} placeholder="Current Temporary Password" className="w-full h-11 px-3 rounded-lg border text-sm" />
          <input required type="password" minLength={8} value={newPwd} onChange={(e) => setNewPwd(e.target.value)} placeholder="New Password (8+ characters)" className="w-full h-11 px-3 rounded-lg border text-sm" />
          <button type="submit" className="touch-btn w-full bg-fci-700 text-white text-sm">Update Password</button>
        </form>
      </div>
    );
  }

  return (
    <Layout
      user={user}
      activeTab={activeTab}
      onTabChange={setActiveTab}
      lang={lang}
      onToggleLang={() => setLang((l) => (l === "en" ? "hi" : "en"))}
      onLogout={handleLogout}
      offlineCount={offlineCount}
      onSyncOffline={handleSyncOffline}
      onRefreshAccess={() => void handleRefreshAccess()}
      refreshingAccess={refreshingAccess}
    >
      {accessError && <p role="alert" className="mb-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{accessError}</p>}
      {legacyOfflineCount > 0 && <div className="mb-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
        Older offline drafts are preserved on this device and need an administrator to confirm their original account before syncing.
        {user.role === "ADMIN" && <button type="button" className="ml-2 underline" onClick={() => setReviewLegacy(true)}>Review older drafts</button>}
      </div>}
      {reviewLegacy && user.role === "ADMIN" && <LegacyOfflineReview onClose={() => setReviewLegacy(false)} onChanged={() => {
        setLegacyOfflineCount(getLegacyOfflineQueue().length); setOfflineCount(getOfflineQueue(String(user.id)).length);
      }} />}
      {activeTab === "dashboard" && <DashboardPage user={user} masters={masters} lang={lang} />}
      {activeTab === "receipt" && (
        <OperationsPage key={`RECEIPT-${accessVersion}`} onRefreshMasters={loadMasters} kind="RECEIPT" user={user} masters={masters} lang={lang} onOfflineQueued={() => {
          if (userId.current === user.id) setOfflineCount(getOfflineQueue(String(user.id)).length);
        }} />
      )}
      {activeTab === "issue" && (
        <DailyIssuePage key={`ISSUE-${accessVersion}`} user={user} masters={masters} onRefreshMasters={loadMasters} />
      )}
      {activeTab === "labour" && <LabourManagementPage key={`LABOUR-${accessVersion}`} masters={masters} />}
      {activeTab === "truck" && <TruckManagementPage key={`TRUCK-${accessVersion}`} masters={masters} canImport={user.role === "ADMIN"} />}
      {activeTab === "workslip" && user.role === "ADMIN" && <WorkslipManagementPage masters={masters} />}
      {activeTab === "bill" && user.role === "ADMIN" && <BillManagementPage masters={masters} />}
      {activeTab === "contract" && user.role === "ADMIN" && <ContractRatePage masters={masters} onRefreshMasters={loadMasters} />}
      {activeTab === "users" && user.role === "ADMIN" && <UserManagementPage masters={masters} />}
      {activeTab === "reports" && user.role === "ADMIN" && <ReportsMISPage />}
      {activeTab === "audit" && user.role === "ADMIN" && <AuditTrailPage />}
      {activeTab === "settings" && user.role === "ADMIN" && <SettingsPage masters={masters} onRefreshMasters={loadMasters} />}
    </Layout>
  );
}
