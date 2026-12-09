"use client";

import { Suspense, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { toast } from "sonner";
import { PublicNavbar } from "@/shared/components/PublicNavbar";
import { apiRequest } from "@/shared/lib/api";

function VerifyEmailInner() {
  const params = useSearchParams();
  const [token, setToken] = useState(params.get("token") || "");
  const [verified, setVerified] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiRequest("/auth/verify-email", {
        method: "POST",
        body: JSON.stringify({ token }),
      });
      setVerified(true);
      toast.success("Email verified!");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Verification failed");
    }
  };

  return (
    <div className="sf-card mx-auto max-w-md p-7">
      <h1 className="text-xl font-bold">Verify your email</h1>
      {verified ? (
        <div className="mt-4 space-y-3 text-sm">
          <p className="text-[var(--success-fg)]">Your email has been verified.</p>
          <Link href="/dashboard" className="sf-pill-btn inline-block bg-[var(--accent)] px-5 py-2 text-white">
            Go to Dashboard
          </Link>
        </div>
      ) : (
        <form onSubmit={submit} className="mt-4 space-y-4">
          <input
            type="text"
            required
            value={token}
            onChange={(e) => setToken(e.target.value)}
            placeholder="Paste verification token"
            className="w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3.5 py-2.5 font-mono text-sm"
          />
          <button type="submit" className="sf-pill-btn w-full bg-[var(--accent)] py-2.5 text-sm font-semibold text-white">
            Verify email
          </button>
        </form>
      )}
    </div>
  );
}

export default function VerifyEmailPage() {
  return (
    <div className="min-h-screen bg-[var(--bg)]">
      <PublicNavbar />
      <main className="px-4 py-14">
        <Suspense fallback={<div className="mx-auto max-w-md sf-card p-6 text-center text-sm">Loading...</div>}>
          <VerifyEmailInner />
        </Suspense>
      </main>
    </div>
  );
}
