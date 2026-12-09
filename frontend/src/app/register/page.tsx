"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { Loader2 } from "lucide-react";
import { PublicNavbar } from "@/shared/components/PublicNavbar";
import { apiRequest } from "@/shared/lib/api";
import { useAuth, UserProfile } from "@/shared/providers/AppProviders";

const registerSchema = z
  .object({
    full_name: z.string().min(2, "Enter your full name (min 2 characters)"),
    email: z.string().email("Enter a valid email address"),
    password: z
      .string()
      .min(8, "Password must be at least 8 characters")
      .regex(/[A-Za-z]/, "Include at least one letter")
      .regex(/\d/, "Include at least one number"),
    confirm_password: z.string(),
    preferred_daily_minutes: z.enum(["30", "60", "90", "120"]),
  })
  .refine((data) => data.password === data.confirm_password, {
    message: "Passwords do not match",
    path: ["confirm_password"],
  });

type RegisterForm = z.infer<typeof registerSchema>;

export default function RegisterPage() {
  const router = useRouter();
  const { setUserSession } = useAuth();
  const [pwValue, setPwValue] = useState("");

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<RegisterForm>({
    resolver: zodResolver(registerSchema),
    defaultValues: { preferred_daily_minutes: "60" },
  });

  const pwStrength =
    (pwValue.length >= 8 ? 1 : 0) +
    (/[A-Z]/.test(pwValue) ? 1 : 0) +
    (/\d/.test(pwValue) ? 1 : 0) +
    (/[^A-Za-z0-9]/.test(pwValue) ? 1 : 0);

  const onSubmit = async (values: RegisterForm) => {
    try {
      const res = await apiRequest<{
        user: UserProfile;
        csrf_token: string;
        dev_verification_token?: string;
      }>("/auth/register", {
        method: "POST",
        body: JSON.stringify({
          full_name: values.full_name,
          email: values.email,
          password: values.password,
          preferred_daily_minutes: Number(values.preferred_daily_minutes),
        }),
      });
      setUserSession(res.user, res.csrf_token);
      toast.success("Account created! Welcome to STUDYFORGE AI.");
      router.push("/dashboard");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Registration failed");
    }
  };

  return (
    <div className="min-h-screen bg-[var(--bg)]">
      <PublicNavbar />
      <main className="px-4 py-12">
        <div className="sf-card mx-auto w-full max-w-md p-7 sm:p-8">
          <h1 className="text-center text-2xl font-bold tracking-tight">
            Create your <span className="italic text-[var(--accent)]">STUDYFORGE</span> account
          </h1>
          <p className="mt-1.5 text-center text-sm text-[var(--text-secondary)]">
            Start converting any video, PDF, or article into a structured course.
          </p>

          <form onSubmit={handleSubmit(onSubmit)} className="mt-6 space-y-4">
            <div>
              <label htmlFor="reg-name" className="block text-xs font-medium text-[var(--text-secondary)]">
                Full name
              </label>
              <input
                id="reg-name"
                type="text"
                {...register("full_name")}
                placeholder="Alex Rivera"
                className="mt-1 w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3.5 py-2.5 text-sm outline-none focus:border-[var(--accent)]"
              />
              {errors.full_name && (
                <p className="mt-1 text-xs text-[var(--error-fg)]">{errors.full_name.message}</p>
              )}
            </div>

            <div>
              <label htmlFor="reg-email" className="block text-xs font-medium text-[var(--text-secondary)]">
                Email address
              </label>
              <input
                id="reg-email"
                type="email"
                {...register("email")}
                placeholder="alex@example.com"
                className="mt-1 w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3.5 py-2.5 text-sm outline-none focus:border-[var(--accent)]"
              />
              {errors.email && (
                <p className="mt-1 text-xs text-[var(--error-fg)]">{errors.email.message}</p>
              )}
            </div>

            <div>
              <label htmlFor="reg-pw" className="block text-xs font-medium text-[var(--text-secondary)]">
                Password
              </label>
              <input
                id="reg-pw"
                type="password"
                {...register("password", {
                  onChange: (e) => setPwValue(e.target.value),
                })}
                placeholder="At least 8 characters with a number"
                className="mt-1 w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3.5 py-2.5 text-sm outline-none focus:border-[var(--accent)]"
              />
              <div className="mt-1.5 flex gap-1">
                {[1, 2, 3, 4].map((lvl) => (
                  <span
                    key={lvl}
                    className={`h-1 flex-1 rounded-full ${
                      pwStrength >= lvl ? "bg-[var(--accent)]" : "bg-[var(--border)]"
                    }`}
                  />
                ))}
              </div>
              {errors.password && (
                <p className="mt-1 text-xs text-[var(--error-fg)]">{errors.password.message}</p>
              )}
            </div>

            <div>
              <label htmlFor="reg-cpw" className="block text-xs font-medium text-[var(--text-secondary)]">
                Confirm password
              </label>
              <input
                id="reg-cpw"
                type="password"
                {...register("confirm_password")}
                placeholder="Repeat password"
                className="mt-1 w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3.5 py-2.5 text-sm outline-none focus:border-[var(--accent)]"
              />
              {errors.confirm_password && (
                <p className="mt-1 text-xs text-[var(--error-fg)]">
                  {errors.confirm_password.message}
                </p>
              )}
            </div>

            <div>
              <label htmlFor="reg-pace" className="block text-xs font-medium text-[var(--text-secondary)]">
                Daily study target
              </label>
              <select
                id="reg-pace"
                {...register("preferred_daily_minutes")}
                className="mt-1 w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3.5 py-2.5 text-sm outline-none focus:border-[var(--accent)]"
              >
                <option value="30">30 minutes / day</option>
                <option value="60">60 minutes / day</option>
                <option value="90">90 minutes / day</option>
                <option value="120">120 minutes / day</option>
              </select>
            </div>

            <button
              type="submit"
              disabled={isSubmitting}
              className="sf-pill-btn flex w-full items-center justify-center gap-2 bg-[var(--accent)] py-2.5 text-sm font-semibold text-white hover:bg-[var(--accent-hover)] disabled:opacity-60"
            >
              {isSubmitting && <Loader2 className="h-4 w-4 animate-spin" />}
              Create Account
            </button>
          </form>

          <p className="mt-5 text-center text-xs text-[var(--text-secondary)]">
            By signing up, you agree to our{" "}
            <Link href="/terms" className="underline">Terms</Link> and{" "}
            <Link href="/privacy" className="underline">Privacy Policy</Link>. Already registered?{" "}
            <Link href="/login" className="font-medium text-[var(--accent)] hover:underline">
              Sign in
            </Link>
          </p>
        </div>
      </main>
    </div>
  );
}
