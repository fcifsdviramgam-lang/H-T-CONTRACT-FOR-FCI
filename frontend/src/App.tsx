import React, { useCallback, useEffect, useRef, useState } from "react";
import { apiFetch, getToken, setToken, syncOfflineQueue } from "./services/api";
import { getOfflineQueue, setOfflineOwner } from "./services/offlineQueue";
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
  const [activeTab, setActiveTab] = useState("dashboard");
  const [lang, setLang] = useState<Language>("en");
  const [masters, setMasters] = useState<MasterBundle>(EMPTY_MASTERS);
  const [offlineCount, setOfflineCount] = useState(getOfflineQueue().length);
  const [curPwd, setCurPwd] = useState("");
  const [newPwd, setNewPwd] = useState("");
  const [pwdErr, setPwdErr] = useState("");
  const [accessError, setAccessError] = useState("");
  const [masterDataError, setMasterDataError] = useState("");
  const [refreshingAccess, setRefreshingAccess] = useState(false);
  const [accessVersion, setAccessVersion] = useState(0);

  const mastersRequest = useRef(0);
  const mastersOwnerToken = useRef<string | null>(null);
  const loadMasters = useCallback(async () => {
    const request = ++mastersRequest.current;
    const token = getToken();
    const fresh = { cache: "no-store" } as const;
    const keys = ["depots", "sidings", "godowns", "commodities", "contractors", "contracts", "activityTypes"] as const;
    const results = await Promise.allSettled([
      apiFetch<any[]>("/api/v1/masters/depots", fresh),
      apiFetch<any[]>("/api/v1/masters/sidings", fresh),
      apiFetch<any[]>("/api/v1/masters/godowns", fresh),
      apiFetch<any[]>("/api/v1/masters/commodities", fresh),
      apiFetch<any[]>("/api/v1/masters/contractors", fresh),
      apiFetch<any[]>("/api/v1/contracts", fresh),
      apiFetch<any[]>("/api/v1/masters/activity-types", fresh),
    ]);
    const failed = keys.filter((_, index) => results[index].status === "rejected");
    if (request === mastersRequest.current && token && getToken() === token) {
      const sameUser = mastersOwnerToken.current === token;
      setMasters((current) => {
        const previous = sameUser ? current : EMPTY_MASTERS;
        const next = { ...previous };
        keys.forEach((key, index) => {
          const result = results[index];
          if (result.status === "fulfilled") next[key] = result.value;
        });
        return next;
      });
      mastersOwnerToken.current = token;
      setMasterDataError(failed.length
        ? `Some master data could not be refreshed: ${failed.join(", ")}. Retry when the connection is available.`
        : "");
    }
    return failed;
  }, []);

  const refreshOperationMasters = useCallback(async () => {
    const failed = await loadMasters();
    if (failed.some((key) => ["contracts", "contractors", "depots"].includes(key))) {
      throw new Error("Contract selection data could not be refreshed.");
    }
  }, [loadMasters]);

  useEffect(() => {
    if (!getToken()) {
      setCheckingAuth(false);
      return;
    }
    apiFetch<AuthUser>("/api/v1/auth/me")
      .then((u) => {
        setOfflineOwner(u.id);
        setOfflineCount(getOfflineQueue().length);
        setUser(u);
        if (!u.must_change_password) return loadMasters();
      })
      .catch(() => { setToken(null); setUser(null); setMasters(EMPTY_MASTERS); })
      .finally(() => setCheckingAuth(false));
  }, []);

  const handleLogin = async (u: AuthUser) => {
    setOfflineOwner(u.id);
    setOfflineCount(getOfflineQueue().length);
    if (!u.must_change_password) await loadMasters();
    setUser(u);
  };

  const handleLogout = async () => {
    try {
      await apiFetch('/api/v1/auth/logout', { method: 'POST' });
    } catch {
      // Local sign-out remains available when the network or session is unavailable.
    }
    setToken(null);
    setOfflineOwner(null);
    setUser(null);
    setMasters(EMPTY_MASTERS);
    mastersOwnerToken.current = null;
    setMasterDataError("");
    setActiveTab("dashboard");
    setAccessError("");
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
      setAccessError(error instanceof Error ? error.message : "Could not refresh access. Try again.");
    } finally {
      setRefreshingAccess(false);
    }
  };

  const handleForcedPasswordChange = async (e: React.FormEvent) => {
    e.preventDefault();
    setPwdErr("");
    try {
      const result = await apiFetch<{ access_token: string }>("/api/v1/auth/change-password", {
        method: "POST",
        body: JSON.stringify({ current_password: curPwd, new_password: newPwd }),
      });
      setToken(result.access_token);
      setCurPwd("");
      setNewPwd("");
      setUser((prev) => (prev ? { ...prev, must_change_password: false } : null));
      await loadMasters();
    } catch (err: any) {
      setPwdErr(err.message);
    }
  };

  const handleSyncOffline = async () => {
    const res = await syncOfflineQueue();
    setOfflineCount(getOfflineQueue().length);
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
    return <LoginPage onLoginSuccess={handleLogin} />;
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
      {masterDataError && <p role="alert" className="mb-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">{masterDataError}</p>}
      {activeTab === "dashboard" && <DashboardPage user={user} masters={masters} lang={lang} />}
      {activeTab === "receipt" && (
        <OperationsPage key={`RECEIPT-${accessVersion}`} onRefreshMasters={refreshOperationMasters} kind="RECEIPT" user={user} masters={masters} lang={lang} onOfflineQueued={() => setOfflineCount(getOfflineQueue().length)} />
      )}
      {activeTab === "issue" && (
        <DailyIssuePage key={`ISSUE-${accessVersion}`} user={user} masters={masters} onRefreshMasters={refreshOperationMasters} />
      )}
      {activeTab === "labour" && <LabourManagementPage key={`LABOUR-${accessVersion}`} masters={masters} />}
      {activeTab === "truck" && <TruckManagementPage key={`TRUCK-${accessVersion}`} masters={masters} canImport={user.role === "ADMIN"} />}
      {activeTab === "workslip" && user.role === "ADMIN" && <WorkslipManagementPage masters={masters} />}
      {activeTab === "bill" && user.role === "ADMIN" && <BillManagementPage masters={masters} />}
      {activeTab === "contract" && user.role === "ADMIN" && <ContractRatePage masters={masters} onRefreshMasters={refreshOperationMasters} />}
      {activeTab === "users" && user.role === "ADMIN" && <UserManagementPage masters={masters} />}
      {activeTab === "reports" && user.role === "ADMIN" && <ReportsMISPage />}
      {activeTab === "audit" && user.role === "ADMIN" && <AuditTrailPage />}
      {activeTab === "settings" && user.role === "ADMIN" && <SettingsPage masters={masters} onRefreshMasters={async () => { await loadMasters(); }} />}
    </Layout>
  );
}
