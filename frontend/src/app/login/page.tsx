"use client";

import { Suspense, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { Eye, EyeOff, Loader2, ShieldCheck } from "lucide-react";
import { PublicNavbar } from "@/shared/components/PublicNavbar";
import { API_BASE, ApiError, apiRequest } from "@/shared/lib/api";
import { useAuth, UserProfile } from "@/shared/providers/AppProviders";

const loginSchema = z.object({
  email: z.string().email("Enter a valid email address"),
  password: z.string().min(1, "Password is required"),
  totp_code: z.string().optional(),
});

type LoginForm = z.infer<typeof loginSchema>;

function LoginCard() {
  const router = useRouter();
  const params = useSearchParams();
  const { setUserSession } = useAuth();
  const [showPw, setShowPw] = useState(false);
  const [needsTotp, setNeedsTotp] = useState(false);
  const [oauthStatus, setOauthStatus] = useState<Record<string, boolean>>({});
  const [exchangingOauth, setExchangingOauth] = useState(false);
  const oauthHandledRef = useRef(false);

  const callbackUrl = params.get("callbackUrl") || params.get("next") || "/dashboard";
  const oauthCode = params.get("oauth_code");
  const oauthError = params.get("oauth_error");

  useEffect(() => {
    apiRequest<Record<string, boolean>>("/auth/oauth/providers")
      .then(setOauthStatus)
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (oauthHandledRef.current) return;
    if (oauthError) {
      oauthHandledRef.current = true;
      toast.error(oauthError);
      router.replace("/login");
      return;
    }
    if (oauthCode) {
      oauthHandledRef.current = true;
      setExchangingOauth(true);
      apiRequest<{ user: UserProfile; csrf_token: string }>("/auth/oauth/exchange", {
        method: "POST",
        body: JSON.stringify({ code: oauthCode }),
      })
        .then((res) => {
          setUserSession(res.user, res.csrf_token);
          toast.success("Signed in successfully!");
          router.replace("/dashboard");
        })
        .catch((err) => {
          toast.error(err instanceof Error ? err.message : "OAuth sign-in failed");
          setExchangingOauth(false);
          router.replace("/login");
        });
    }
  }, [oauthCode, oauthError, router, setUserSession]);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginForm>({
    resolver: zodResolver(loginSchema),
  });

  const onSubmit = async (values: LoginForm) => {
    try {
      const res = await apiRequest<{ user: UserProfile; csrf_token: string }>("/auth/login", {
        method: "POST",
        body: JSON.stringify(values),
      });
      setUserSession(res.user, res.csrf_token);
      toast.success("Welcome back!");
      router.push(callbackUrl.startsWith("/") ? callbackUrl : "/dashboard");
    } catch (err) {
      if (err instanceof ApiError && err.code === "TOTP_REQUIRED") {
        setNeedsTotp(true);
        toast.info("Enter your 6-digit authenticator code to continue.");
        return;
      }
      toast.error(err instanceof Error ? err.message : "Sign in failed");
    }
  };

  if (exchangingOauth) {
    return (
      <div className="sf-card mx-auto w-full max-w-md p-8 text-center">
        <Loader2 className="mx-auto h-6 w-6 animate-spin text-[var(--accent)]" />
        <p className="mt-3 text-sm text-[var(--text-secondary)]">Completing sign-in...</p>
      </div>
    );
  }

  return (
    <div className="sf-card mx-auto w-full max-w-md p-7 sm:p-8">
      <div className="text-center">
        <span className="inline-block rounded-full bg-[var(--accent-soft)] px-3 py-1 text-xs font-medium text-[var(--accent)]">
          No distraction between your studies
        </span>
        <h1 className="mt-4 text-2xl font-bold tracking-tight">
          Pick up where you <span className="italic text-[var(--accent)]">left off.</span>
        </h1>
        <p className="mt-1.5 text-sm text-[var(--text-secondary)]">
          Your streak, your plan, and your notes are waiting.
        </p>
      </div>

      {/* OAuth quick buttons */}
      <div className="mt-6 grid grid-cols-3 gap-2.5">
        {(["google", "github", "x"] as const).map((provider) => {
          const enabled = oauthStatus[provider];
          const label = provider === "google" ? "Google" : provider === "github" ? "GitHub" : "X";
          return (
            <button
              key={provider}
              type="button"
              onClick={() => {
                if (!enabled) {
                  toast.info(`${label} OAuth is ready once client keys are added in .env.`);
                  return;
                }
                window.location.href = `${API_BASE}/auth/oauth/${provider}/start`;
              }}
              className="rounded-full border border-[var(--border)] bg-[var(--bg)] py-2 text-xs font-medium hover:border-[var(--accent)] transition-colors"
            >
              {label}
            </button>
          );
        })}
      </div>

      <div className="my-5 flex items-center gap-3 text-xs text-[var(--text-secondary)]">
        <span className="h-px flex-1 bg-[var(--border)]" />
        <span>or continue with email</span>
        <span className="h-px flex-1 bg-[var(--border)]" />
      </div>

      <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        <div>
          <label htmlFor="login-email" className="block text-xs font-medium text-[var(--text-secondary)]">
            Email address
          </label>
          <input
            id="login-email"
            type="email"
            autoComplete="email"
            {...register("email")}
            placeholder="you@example.com"
            className="mt-1 w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3.5 py-2.5 text-sm outline-none focus:border-[var(--accent)]"
          />
          {errors.email && <p className="mt-1 text-xs text-[var(--error-fg)]">{errors.email.message}</p>}
        </div>

        <div>
          <div className="flex items-center justify-between">
            <label htmlFor="login-pw" className="block text-xs font-medium text-[var(--text-secondary)]">
              Password
            </label>
            <Link href="/forgot-password" className="text-xs text-[var(--accent)] hover:underline">
              Forgot password?
            </Link>
          </div>
          <div className="relative mt-1">
            <input
              id="login-pw"
              type={showPw ? "text" : "password"}
              autoComplete="current-password"
              {...register("password")}
              placeholder="••••••••"
              className="w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3.5 py-2.5 pr-10 text-sm outline-none focus:border-[var(--accent)]"
            />
            <button
              type="button"
              onClick={() => setShowPw((v) => !v)}
              aria-label="Toggle password visibility"
              className="absolute right-3 top-2.5 text-[var(--text-secondary)]"
            >
              {showPw ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
            </button>
          </div>
          {errors.password && (
            <p className="mt-1 text-xs text-[var(--error-fg)]">{errors.password.message}</p>
          )}
        </div>

        {needsTotp && (
          <div>
            <label htmlFor="totp-code" className="flex items-center gap-1.5 text-xs font-medium text-[var(--accent)]">
              <ShieldCheck className="h-3.5 w-3.5" /> 6-Digit Authenticator Code
            </label>
            <input
              id="totp-code"
              type="text"
              inputMode="numeric"
              maxLength={6}
              {...register("totp_code")}
              placeholder="123456"
              className="mt-1 w-full rounded-xl border border-[var(--accent)] bg-[var(--bg)] px-3.5 py-2.5 font-mono text-sm outline-none"
            />
          </div>
        )}

        <button
          type="submit"
          disabled={isSubmitting}
          className="sf-pill-btn flex w-full items-center justify-center gap-2 bg-[var(--accent)] py-2.5 text-sm font-semibold text-white hover:bg-[var(--accent-hover)] disabled:opacity-60"
        >
          {isSubmitting && <Loader2 className="h-4 w-4 animate-spin" />}
          Sign in
        </button>
      </form>

      <p className="mt-5 text-center text-xs text-[var(--text-secondary)]">
        New to STUDYFORGE AI?{" "}
        <Link href="/register" className="font-medium text-[var(--accent)] hover:underline">
          Create an account
        </Link>
      </p>
    </div>
  );
}

export default function LoginPage() {
  return (
    <div className="min-h-screen bg-[var(--bg)]">
      <PublicNavbar />
      <main className="px-4 py-14">
        <Suspense fallback={<div className="mx-auto max-w-md sf-card p-8 text-center text-sm">Loading...</div>}>
          <LoginCard />
        </Suspense>
      </main>
    </div>
  );
}
