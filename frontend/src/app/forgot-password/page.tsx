"use client";

import { useState } from "react";
import Link from "next/link";
import { toast } from "sonner";
import { PublicNavbar } from "@/shared/components/PublicNavbar";
import { apiRequest } from "@/shared/lib/api";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [loading, setLoading] = useState(false);
  const [devToken, setDevToken] = useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    try {
      const res = await apiRequest<{ sent: boolean; dev_reset_token?: string }>(
        "/auth/forgot-password",
        { method: "POST", body: JSON.stringify({ email }) }
      );
      toast.success("If an account exists, reset instructions have been issued.");
      if (res.dev_reset_token) setDevToken(res.dev_reset_token);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to submit request");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[var(--bg)]">
      <PublicNavbar />
      <main className="px-4 py-14">
        <div className="sf-card mx-auto max-w-md p-7">
          <h1 className="text-xl font-bold">Reset your password</h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Enter your account email to receive a password reset token.
          </p>
          <form onSubmit={submit} className="mt-5 space-y-4">
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              className="w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3.5 py-2.5 text-sm outline-none focus:border-[var(--accent)]"
            />
            <button
              type="submit"
              disabled={loading}
              className="sf-pill-btn w-full bg-[var(--accent)] py-2.5 text-sm font-semibold text-white"
            >
              {loading ? "Sending..." : "Send reset link"}
            </button>
          </form>
          {devToken && (
            <div className="mt-4 rounded-xl border border-[var(--border)] bg-[var(--bg)] p-3 text-xs">
              <p className="font-medium">Development Reset Token:</p>
              <Link
                href={`/reset-password?token=${encodeURIComponent(devToken)}`}
                className="mt-1 block break-all font-mono text-[var(--accent)] underline"
              >
                Continue to reset password →
              </Link>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
