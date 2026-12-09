"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { ShieldCheck, Trash2 } from "lucide-react";
import { apiRequest } from "@/shared/lib/api";
import { useAuth, UserProfile } from "@/shared/providers/AppProviders";

interface SessionItem {
  id: string;
  user_agent: string | null;
  ip_address: string | null;
  created_at: string;
  is_current: boolean;
}

export default function SettingsPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { user, setUserSession, logout } = useAuth();

  const [fullName, setFullName] = useState(user?.full_name || "");
  const [dailyMins, setDailyMins] = useState<30 | 60 | 90 | 120>(
    user?.preferred_daily_minutes || 60
  );
  const [language, setLanguage] = useState(user?.preferred_language || "English");

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");

  const [totpSecret, setTotpSecret] = useState<string | null>(null);
  const [totpCode, setTotpCode] = useState("");

  const { data: sessions } = useQuery({
    queryKey: ["user-sessions"],
    queryFn: () => apiRequest<SessionItem[]>("/users/me/sessions"),
  });

  const saveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const updated = await apiRequest<UserProfile>("/users/me", {
        method: "PATCH",
        body: JSON.stringify({
          full_name: fullName,
          preferred_daily_minutes: dailyMins,
          preferred_language: language,
        }),
      });
      setUserSession(updated);
      toast.success("Profile preferences saved");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Could not save profile");
    }
  };

  const changePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiRequest("/users/me/change-password", {
        method: "POST",
        body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
      });
      setCurrentPassword("");
      setNewPassword("");
      toast.success("Password updated");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Password update failed");
    }
  };

  const start2FA = async () => {
    const res = await apiRequest<{ secret: string }>("/users/me/2fa/setup", { method: "POST" });
    setTotpSecret(res.secret);
  };

  const confirm2FA = async () => {
    try {
      await apiRequest("/users/me/2fa/enable", {
        method: "POST",
        body: JSON.stringify({ code: totpCode }),
      });
      toast.success("Two-factor authentication enabled");
      setTotpSecret(null);
      setTotpCode("");
      if (user) setUserSession({ ...user, totp_enabled: true });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Invalid code");
    }
  };

  const revokeSession = async (id: string) => {
    await apiRequest(`/users/me/sessions/${id}`, { method: "DELETE" });
    toast.success("Session revoked");
    queryClient.invalidateQueries({ queryKey: ["user-sessions"] });
  };

  const deleteAccount = async () => {
    if (!window.confirm("Permanently delete your account and sign out?")) return;
    await apiRequest("/users/me", { method: "DELETE" });
    await logout();
    router.push("/");
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Account & Learning Settings</h1>
        <p className="text-sm text-[var(--text-secondary)]">
          Manage your study defaults, security controls, and active sessions.
        </p>
      </div>

      {/* Profile */}
      <form onSubmit={saveProfile} className="sf-card space-y-4 p-6">
        <h2 className="text-base font-semibold">Learning Preferences</h2>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="block text-xs text-[var(--text-secondary)]">Full Name</label>
            <input
              type="text"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3.5 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs text-[var(--text-secondary)]">Preferred Daily Study Time</label>
            <select
              value={dailyMins}
              onChange={(e) => setDailyMins(Number(e.target.value) as 30 | 60 | 90 | 120)}
              className="mt-1 w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3.5 py-2 text-sm"
            >
              <option value={30}>30 minutes</option>
              <option value={60}>60 minutes</option>
              <option value={90}>90 minutes</option>
              <option value={120}>120 minutes</option>
            </select>
          </div>
          <div>
            <label className="block text-xs text-[var(--text-secondary)]">Language</label>
            <input
              type="text"
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3.5 py-2 text-sm"
            />
          </div>
        </div>
        <button type="submit" className="sf-pill-btn bg-[var(--accent)] px-5 py-2 text-xs font-semibold text-white">
          Save Preferences
        </button>
      </form>

      {/* Password */}
      <form onSubmit={changePassword} className="sf-card space-y-4 p-6">
        <h2 className="text-base font-semibold">Change Password</h2>
        <div className="grid gap-4 sm:grid-cols-2">
          <input
            type="password"
            required
            value={currentPassword}
            onChange={(e) => setCurrentPassword(e.target.value)}
            placeholder="Current password"
            className="rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3.5 py-2 text-sm"
          />
          <input
            type="password"
            required
            minLength={8}
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            placeholder="New password (8+ chars, with number)"
            className="rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3.5 py-2 text-sm"
          />
        </div>
        <button type="submit" className="sf-pill-btn border border-[var(--border)] px-5 py-2 text-xs font-semibold">
          Update Password
        </button>
      </form>

      {/* 2FA */}
      <section className="sf-card space-y-3 p-6">
        <h2 className="flex items-center gap-2 text-base font-semibold">
          <ShieldCheck className="h-4 w-4 text-[var(--accent)]" /> Two-Factor Authentication (TOTP)
        </h2>
        <p className="text-xs text-[var(--text-secondary)]">
          Status: <strong>{user?.totp_enabled ? "Enabled" : "Not enabled"}</strong>
        </p>
        {!user?.totp_enabled && !totpSecret && (
          <button
            type="button"
            onClick={start2FA}
            className="sf-pill-btn bg-[var(--accent-soft)] px-4 py-2 text-xs font-semibold text-[var(--accent)]"
          >
            Setup Authenticator App
          </button>
        )}
        {totpSecret && (
          <div className="space-y-3 rounded-xl border border-[var(--border)] bg-[var(--bg)] p-4 text-xs">
            <p>Add this secret key to your authenticator app:</p>
            <p className="font-mono text-sm font-semibold">{totpSecret}</p>
            <div className="flex gap-2">
              <input
                type="text"
                value={totpCode}
                onChange={(e) => setTotpCode(e.target.value)}
                placeholder="Enter 6-digit code"
                className="rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-1.5 font-mono"
              />
              <button
                type="button"
                onClick={confirm2FA}
                className="sf-pill-btn bg-[var(--accent)] px-4 py-1.5 font-semibold text-white"
              >
                Verify & Enable
              </button>
            </div>
          </div>
        )}
      </section>

      {/* Active Sessions */}
      <section className="sf-card p-6">
        <h2 className="text-base font-semibold">Active Sessions</h2>
        <div className="mt-3 space-y-2">
          {sessions?.map((s) => (
            <div
              key={s.id}
              className="flex items-center justify-between rounded-xl border border-[var(--border)] bg-[var(--bg)] px-4 py-2.5 text-xs"
            >
              <div>
                <p className="font-medium">
                  {s.is_current ? "Current Session" : "Session"} · {s.ip_address || "local"}
                </p>
                <p className="truncate max-w-md text-[var(--text-secondary)]">{s.user_agent || "Browser"}</p>
              </div>
              {!s.is_current && (
                <button
                  type="button"
                  onClick={() => revokeSession(s.id)}
                  className="text-[var(--error-fg)] hover:underline"
                >
                  Revoke
                </button>
              )}
            </div>
          ))}
        </div>
      </section>

      {/* Danger Zone */}
      <section className="sf-card border-[var(--error-fg)]/30 p-6">
        <h2 className="text-base font-semibold text-[var(--error-fg)]">Delete Account</h2>
        <p className="mt-1 text-xs text-[var(--text-secondary)]">
          Soft-deletes your account and immediately revokes all active sessions.
        </p>
        <button
          type="button"
          onClick={deleteAccount}
          className="sf-pill-btn mt-4 inline-flex items-center gap-1.5 bg-[var(--error-fg)] px-4 py-2 text-xs font-semibold text-white"
        >
          <Trash2 className="h-3.5 w-3.5" /> Delete My Account
        </button>
      </section>
    </div>
  );
}
