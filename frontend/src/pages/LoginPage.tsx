import React, { useState } from "react";
import { ShieldCheck, Lock } from "lucide-react";
import { apiFetch, setToken } from "../services/api";
import { AuthUser } from "../types";

interface LoginPageProps {
  onLoginSuccess: (user: AuthUser) => void | Promise<void>;
}

export const LoginPage: React.FC<LoginPageProps> = ({ onLoginSuccess }) => {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [showPassword, setShowPassword] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (loading) return;
    setError("");
    setLoading(true);
    try {
      const res = await apiFetch<{ access_token: string; user: AuthUser }>("/api/v1/auth/login", {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
      setToken(res.access_token);
      await onLoginSuccess(res.user);
    } catch (err: any) {
      setError(err.message || "Sign in failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-100 p-4">
      <div className="w-full max-w-md bg-white rounded-2xl shadow-sm border border-slate-200 p-6 md:p-8">
        <div className="flex items-center gap-3 mb-6">
          <div className="w-11 h-11 rounded-xl bg-fci-700 text-white flex items-center justify-center">
            <ShieldCheck className="w-6 h-6" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-slate-900">H&amp;T Contract of FCI</h1>
            <p className="text-xs text-slate-500">Food Corporation of India — Handling &amp; Transport Portal</p>
          </div>
        </div>

        {error && (
          <div role="alert" className="mb-4 p-3 rounded-lg bg-red-50 border border-red-200 text-sm text-red-700">{error}</div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="login-username" className="block text-sm font-medium text-slate-700 mb-1">Username</label>
            <input
              id="login-username"
              type="text"
              required
              autoCapitalize="none"
              spellCheck={false}
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="Enter username"
              className="w-full h-11 px-3 rounded-lg border border-slate-300 text-sm"
            />
          </div>
          <div>
            <label htmlFor="login-password" className="block text-sm font-medium text-slate-700 mb-1">Password</label>
            <input
              id="login-password"
              type={showPassword ? "text" : "password"}
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter password"
              className="w-full h-11 px-3 rounded-lg border border-slate-300 text-sm"
            />
            <button type="button" aria-controls="login-password" aria-pressed={showPassword} onClick={() => setShowPassword((v) => !v)} className="min-h-[44px] text-sm font-medium text-fci-700 px-1">
              {showPassword ? "Hide password" : "Show password"}
            </button>
            <p className="text-xs text-slate-600">Forgot your password? Field users can request a reset from their administrator. Administrators should contact the authorized application owner for account recovery.</p>
          </div>
          <button
            type="submit"
            disabled={loading}
            aria-busy={loading}
            className="touch-btn w-full bg-fci-700 hover:bg-fci-800 text-white flex items-center justify-center gap-2 disabled:opacity-50"
          >
            <Lock className="w-4 h-4" />
            {loading ? "Signing in..." : "Sign In"}
          </button>
        </form>

        <p className="mt-6 text-xs text-slate-500 text-center">
          Authorized FCI Administrators &amp; Depot/Railhead Field Operators only. All logins are recorded in the Audit Trail.
        </p>
      </div>
    </div>
  );
};
