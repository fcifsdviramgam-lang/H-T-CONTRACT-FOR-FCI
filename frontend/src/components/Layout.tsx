import React from "react";
import {
  LayoutDashboard,
  ArrowDownToLine,
  ArrowUpFromLine,
  Users,
  Truck,
  FileSpreadsheet,
  ReceiptIndianRupee,
  FileText,
  UserCog,
  BarChart3,
  ShieldCheck,
  Settings,
  LogOut,
  RefreshCw,
  WifiOff,
  Languages,
} from "lucide-react";
import { AuthUser, Language } from "../types";
import { t } from "../i18n/translations";

interface LayoutProps {
  user: AuthUser;
  activeTab: string;
  onTabChange: (tab: string) => void;
  lang: Language;
  onToggleLang: () => void;
  onLogout: () => void;
  offlineCount: number;
  onSyncOffline: () => void;
  onRefreshAccess: () => void;
  refreshingAccess: boolean;
  children: React.ReactNode;
}

const ADMIN_TABS = [
  { id: "dashboard", icon: LayoutDashboard, labelKey: "dashboard" },
  { id: "receipt", icon: ArrowDownToLine, labelKey: "receipt" },
  { id: "issue", icon: ArrowUpFromLine, labelKey: "issue" },
  { id: "labour", icon: Users, labelKey: "labour" },
  { id: "truck", icon: Truck, labelKey: "truck" },
  { id: "workslip", icon: FileSpreadsheet, labelKey: "workslip" },
  { id: "bill", icon: ReceiptIndianRupee, labelKey: "bill" },
  { id: "contract", icon: FileText, labelKey: "contract" },
  { id: "users", icon: UserCog, labelKey: "users" },
  { id: "reports", icon: BarChart3, labelKey: "reports" },
  { id: "audit", icon: ShieldCheck, labelKey: "audit" },
  { id: "settings", icon: Settings, labelKey: "settings" },
];

const FIELD_TABS = ADMIN_TABS.slice(0, 5);

export const Layout: React.FC<LayoutProps> = ({
  user,
  activeTab,
  onTabChange,
  lang,
  onToggleLang,
  onLogout,
  offlineCount,
  onSyncOffline,
  onRefreshAccess,
  refreshingAccess,
  children,
}) => {
  const tabs = user.role === "ADMIN" ? ADMIN_TABS : FIELD_TABS.filter((tb) => tb.id === "dashboard" || user.module_permissions.includes(tb.id));

  return (
    <div className="min-h-screen flex flex-col md:flex-row bg-slate-50 text-slate-900">
      {/* Desktop Sidebar */}
      <aside className="no-print hidden md:flex md:flex-col w-64 bg-fci-900 text-slate-100 shrink-0">
        <div className="p-4 border-b border-fci-800">
          <h1 className="text-base font-bold tracking-tight text-white">{t(lang, "appTitle")}</h1>
          <p className="text-xs text-emerald-200/80 mt-0.5">{t(lang, "appSubtitle")}</p>
        </div>
        <nav className="flex-1 overflow-y-auto p-2 space-y-1">
          {tabs.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => onTabChange(item.id)}
                aria-current={active ? "page" : undefined}
                className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                  active ? "bg-fci-600 text-white shadow-sm" : "text-slate-300 hover:bg-fci-800 hover:text-white"
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span className="truncate">{t(lang, item.labelKey)}</span>
              </button>
            );
          })}
        </nav>
        <div className="p-3 border-t border-fci-800 text-xs text-slate-300 space-y-2">
          <div>
            <div className="font-semibold text-white">{user.full_name}</div>
            <div className="text-emerald-300">{user.role === "ADMIN" ? "Administrator" : "Field User"}</div>
          </div>
          <button
            onClick={onLogout}
            className="w-full flex items-center justify-center gap-2 py-2 px-3 rounded-lg bg-fci-800 hover:bg-red-700/80 text-white transition-colors"
          >
            <LogOut className="w-3.5 h-3.5" />
            {t(lang, "logout")}
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0 pb-20 md:pb-0">
        <header className="no-print sticky top-0 z-20 bg-white border-b border-slate-200 px-4 py-2.5 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 min-w-0">
            <span className="md:hidden font-bold text-fci-800 text-sm truncate">{t(lang, "appTitle")}</span>
            <span className="hidden md:inline text-sm font-semibold text-slate-700">
              {t(lang, tabs.find((x) => x.id === activeTab)?.labelKey || "dashboard")}
            </span>
          </div>
          <div className="flex items-center gap-2">
            <button type="button" disabled={refreshingAccess} onClick={onRefreshAccess}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 text-xs font-semibold disabled:opacity-50">
              <RefreshCw className="w-3.5 h-3.5" />{refreshingAccess ? "Refreshing…" : "Refresh access"}
            </button>
            {offlineCount > 0 && (
              <button
                onClick={onSyncOffline}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-100 text-amber-900 text-xs font-semibold border border-amber-300"
              >
                <WifiOff className="w-3.5 h-3.5" />
                {t(lang, "offlineQueue")} ({offlineCount})
                <RefreshCw className="w-3 h-3 ml-1" />
              </button>
            )}
            <button
              onClick={onToggleLang}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-slate-50 hover:bg-slate-100 text-xs font-semibold text-slate-700"
            >
              <Languages className="w-3.5 h-3.5" />
              {lang === "en" ? "हिन्दी" : "English"}
            </button>
            <button onClick={onLogout} className="md:hidden p-2 rounded-lg text-slate-600 hover:bg-slate-100" aria-label="Logout">
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </header>

        {user.role === "ADMIN" && (
          <div className="no-print md:hidden px-3 pt-3">
            <label htmlFor="mobile-admin-module" className="block text-xs font-semibold text-slate-600 mb-1">
              {lang === "hi" ? "सभी मॉड्यूल" : "All modules"}
            </label>
            <select
              id="mobile-admin-module"
              value={activeTab}
              onChange={(e) => onTabChange(e.target.value)}
              className="w-full min-h-[44px] rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900"
            >
              {tabs.map((item) => <option key={item.id} value={item.id}>{t(lang, item.labelKey)}</option>)}
            </select>
          </div>
        )}
        <main className="flex-1 p-3 md:p-6 max-w-7xl w-full mx-auto">
          {user.role !== "ADMIN" && !tabs.some((tab) => tab.id !== "dashboard") && <p role="status" className="mb-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
            No work functions are enabled for your account. Ask your administrator to enable them in User Management, then select Refresh access.
          </p>}
          {children}
        </main>
      </div>

      {/* Mobile Bottom Navigation */}
      <nav className="no-print md:hidden fixed bottom-0 inset-x-0 z-30 bg-white border-t border-slate-200 flex overflow-x-auto">
        {tabs.slice(0, 5).map((item) => {
          const Icon = item.icon;
          const active = activeTab === item.id;
          return (
            <button
              key={item.id}
              onClick={() => onTabChange(item.id)}
              aria-current={active ? "page" : undefined}
              aria-label={t(lang, item.labelKey)}
              className={`flex-1 min-w-[70px] flex flex-col items-center justify-center py-2 px-1 text-[11px] font-medium ${
                active ? "text-fci-700 bg-fci-50" : "text-slate-500"
              }`}
            >
              <Icon className="w-5 h-5 mb-0.5" />
              <span className="truncate max-w-[68px]">{t(lang, item.labelKey).split(" ")[0]}</span>
            </button>
          );
        })}
      </nav>
    </div>
  );
};
