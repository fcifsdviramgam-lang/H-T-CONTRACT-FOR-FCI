import React, { useEffect, useState } from "react";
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

  const loadMasters = async () => {
    const [depots, sidings, godowns, commodities, contractors, contracts, activityTypes] = await Promise.all([
      apiFetch<any[]>("/api/v1/masters/depots"),
      apiFetch<any[]>("/api/v1/masters/sidings"),
      apiFetch<any[]>("/api/v1/masters/godowns"),
      apiFetch<any[]>("/api/v1/masters/commodities"),
      apiFetch<any[]>("/api/v1/masters/contractors"),
      apiFetch<any[]>("/api/v1/contracts"),
      apiFetch<any[]>("/api/v1/masters/activity-types"),
    ]);
    setMasters({ depots, sidings, godowns, commodities, contractors, contracts, activityTypes });
  };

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
    setActiveTab("dashboard");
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
        <OperationsPage kind="RECEIPT" user={user} masters={masters} lang={lang} onOfflineQueued={() => setOfflineCount(getOfflineQueue().length)} />
      )}
      {activeTab === "issue" && (
        <OperationsPage kind="ISSUE" user={user} masters={masters} lang={lang} onOfflineQueued={() => setOfflineCount(getOfflineQueue().length)} />
      )}
      {activeTab === "labour" && <LabourManagementPage masters={masters} />}
      {activeTab === "truck" && <TruckManagementPage masters={masters} />}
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
