import React, { useCallback, useEffect, useRef, useState } from "react";
import { apiFetch, getToken, setToken, syncOfflineQueue } from "./services/api";
import { getOfflineQueue } from "./services/offlineQueue";
import { AuthUser, Language, MasterBundle } from "./types";
import { Layout } from "./components/Layout";
import { LoginPage } from "./pages/LoginPage";
import { DashboardPage } from "./pages/DashboardPage";
import { OperationsPage } from "./pages/OperationsPage";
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
    if (!getToken()) {
      setCheckingAuth(false);
      return;
    }
    apiFetch<AuthUser>("/api/v1/auth/me")
      .then((u) => {
        setUser(u);
        return loadMasters();
      })
      .catch(() => setToken(null))
      .finally(() => setCheckingAuth(false));
  }, []);

  const handleLogin = async (u: AuthUser) => {
    setUser(u);
    await loadMasters();
  };

  const handleLogout = () => {
    setToken(null);
    setUser(null);
    setMasters(EMPTY_MASTERS);
    setActiveTab("dashboard");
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
    >
      {activeTab === "dashboard" && <DashboardPage user={user} masters={masters} lang={lang} />}
      {activeTab === "receipt" && (
        <OperationsPage key="RECEIPT" onRefreshMasters={loadMasters} kind="RECEIPT" user={user} masters={masters} lang={lang} onOfflineQueued={() => setOfflineCount(getOfflineQueue().length)} />
      )}
      {activeTab === "issue" && (
        <OperationsPage key="ISSUE" onRefreshMasters={loadMasters} kind="ISSUE" user={user} masters={masters} lang={lang} onOfflineQueued={() => setOfflineCount(getOfflineQueue().length)} />
      )}
      {activeTab === "labour" && <LabourManagementPage masters={masters} />}
      {activeTab === "truck" && <TruckManagementPage masters={masters} canImport={user.role === "ADMIN"} />}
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
