"use client";

import { useEffect, useState } from "react";
import { AuthStatusResponse } from "@/types";
import { bootstrapAdmin, fetchAuthStatus, login, logout } from "@/lib/api-client";

interface AuthGateProps {
  children: (auth: AuthStatusResponse, onLogout: () => Promise<void>) => React.ReactNode;
}

export default function AuthGate({ children }: AuthGateProps) {
  const [status, setStatus] = useState<AuthStatusResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const [email, setEmail] = useState<string>("");
  const [fullName, setFullName] = useState<string>("");
  const [password, setPassword] = useState<string>("");
  const [submitting, setSubmitting] = useState<boolean>(false);

  const checkStatus = async () => {
    setLoading(true);
    setError(null);
    try {
      const s = await fetchAuthStatus();
      setStatus(s);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Unable to reach HireFlow backend.");
      setStatus(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let active = true;
    fetchAuthStatus()
      .then((s) => {
        if (active) {
          setStatus(s);
          setError(null);
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setError(err instanceof Error ? err.message : "Unable to reach HireFlow backend.");
          setStatus(null);
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!status) return;
    setSubmitting(true);
    setError(null);
    try {
      if (status.bootstrap_required) {
        await bootstrapAdmin({ email, full_name: fullName, password });
      } else {
        await login(email, password);
      }
      setPassword("");
      await checkStatus();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleLogout = async () => {
    await logout();
    await checkStatus();
  };

  if (loading) {
    return (
      <div className="bg-white p-12 rounded-xl border border-slate-200 text-center space-y-3">
        <div className="inline-block w-7 h-7 border-4 border-indigo-600 border-t-transparent rounded-full animate-spin" />
        <p className="text-xs font-medium text-slate-600">Checking workspace session...</p>
      </div>
    );
  }

  if (!status) {
    return (
      <div className="max-w-md mx-auto bg-white p-8 rounded-xl border border-rose-200 shadow-xs space-y-4">
        <h2 className="text-base font-bold text-slate-900">Backend Unavailable</h2>
        <p className="text-xs text-rose-700">{error || "Could not connect to HireFlow API."}</p>
        <button
          type="button"
          onClick={checkStatus}
          className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold rounded-lg"
        >
          Retry Connection
        </button>
      </div>
    );
  }

  if (status.auth_enabled && !status.authenticated) {
    const isBootstrap = status.bootstrap_required;
    return (
      <div className="max-w-md mx-auto bg-white p-8 rounded-xl border border-slate-200 shadow-sm space-y-6 mt-6">
        <div className="space-y-1">
          <span className="text-[11px] font-bold uppercase tracking-wider text-indigo-600">
            {isBootstrap ? "First-Time Workspace Setup" : "Recruiter Sign In"}
          </span>
          <h1 className="text-xl font-bold text-slate-900">
            {isBootstrap ? "Create Administrator Account" : "Sign in to HireFlow"}
          </h1>
          <p className="text-xs text-slate-500">
            {isBootstrap
              ? "One-time setup for your organization. Public signup is disabled after initialization."
              : `Organization: ${status.organization}`}
          </p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4 text-xs">
          {isBootstrap && (
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Full Name</label>
              <input
                type="text"
                required
                minLength={2}
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Jane Recruiter"
                className="w-full border border-slate-300 rounded-lg p-2.5 text-slate-900 bg-white focus:outline-indigo-600"
              />
            </div>
          )}

          <div>
            <label className="block font-semibold text-slate-700 mb-1">Email Address</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="recruiter@company.com"
              className="w-full border border-slate-300 rounded-lg p-2.5 text-slate-900 bg-white focus:outline-indigo-600"
            />
          </div>

          <div>
            <label className="block font-semibold text-slate-700 mb-1">Password</label>
            <input
              type="password"
              required
              minLength={isBootstrap ? 8 : 1}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={isBootstrap ? "Minimum 8 characters" : "Enter your password"}
              className="w-full border border-slate-300 rounded-lg p-2.5 text-slate-900 bg-white focus:outline-indigo-600"
            />
          </div>

          {error && (
            <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-700 font-medium">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="w-full py-2.5 bg-indigo-600 hover:bg-indigo-700 disabled:bg-indigo-300 text-white font-bold rounded-lg transition-colors"
          >
            {submitting
              ? "Please wait..."
              : isBootstrap
              ? "Create Admin & Enter Workspace"
              : "Sign In"}
          </button>
        </form>

        <p className="text-[11px] text-slate-500 border-t border-slate-100 pt-4 leading-relaxed">
          Privacy notice: Uploaded resumes and interview responses may be processed by the configured external AI provider (Google Gemini) for evidence extraction and interview assistance. Final hiring decisions always remain with human recruiters.
        </p>
      </div>
    );
  }

  return <>{children(status, handleLogout)}</>;
}
