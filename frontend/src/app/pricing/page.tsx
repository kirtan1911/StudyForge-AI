"use client";

import { useState } from "react";
import Link from "next/link";
import { Check } from "lucide-react";
import { PublicNavbar } from "@/shared/components/PublicNavbar";
import { PublicFooter } from "@/shared/components/PublicFooter";

const TIERS = [
  {
    name: "Starter",
    desc: "Ideal for trying out AI-structured courses.",
    monthly: "$0",
    yearly: "$0",
    features: [
      "Up to 3 AI courses/month",
      "YouTube, PDF & text ingestion",
      "Placement tests & lesson quizzes",
      "Daily study planner & notes",
      "Access to public Community courses",
    ],
    cta: "Start Free",
    popular: false,
  },
  {
    name: "Pro Learner",
    desc: "Built for consistent weekly skill building.",
    monthly: "$12",
    yearly: "$9",
    features: [
      "20 AI courses/month",
      "Full YouTube playlists & large PDFs",
      "Private courses & custom roadmaps",
      "Unlimited RAG AI tutor sessions",
      "Priority generation & export",
    ],
    cta: "Get Pro",
    popular: true,
  },
  {
    name: "Max",
    desc: "For intensive bootcamps and exam prep.",
    monthly: "$24",
    yearly: "$19",
    features: [
      "50 AI courses/month",
      "Extended playlist processing",
      "Advanced analytics & token telemetry",
      "Custom roadmap sharing",
      "Priority support",
    ],
    cta: "Get Max",
    popular: false,
  },
];

export default function PricingPage() {
  const [yearly, setYearly] = useState(true);

  return (
    <div className="min-h-screen bg-[var(--bg)]">
      <PublicNavbar />
      <main className="mx-auto max-w-5xl px-4 py-16">
        <div className="text-center">
          <h1 className="text-4xl font-bold tracking-tight">
            Simple, transparent <span className="italic text-[var(--accent)]">learning plans</span>
          </h1>
          <p className="mt-3 text-sm text-[var(--text-secondary)]">
            Joining existing community courses is always free. Upgrade only when you build more new courses.
          </p>

          <div className="mt-6 inline-flex rounded-full border border-[var(--border)] bg-[var(--surface)] p-1">
            <button
              type="button"
              onClick={() => setYearly(false)}
              className={`rounded-full px-4 py-1.5 text-xs font-medium ${
                !yearly ? "bg-[var(--accent)] text-white" : "text-[var(--text-secondary)]"
              }`}
            >
              Monthly
            </button>
            <button
              type="button"
              onClick={() => setYearly(true)}
              className={`rounded-full px-4 py-1.5 text-xs font-medium ${
                yearly ? "bg-[var(--accent)] text-white" : "text-[var(--text-secondary)]"
              }`}
            >
              Yearly (Save 25%)
            </button>
          </div>
        </div>

        <div className="mt-12 grid gap-6 md:grid-cols-3">
          {TIERS.map((tier) => (
            <div
              key={tier.name}
              className={`sf-card flex flex-col justify-between p-6 ${
                tier.popular ? "border-2 border-[var(--accent)]" : ""
              }`}
            >
              <div>
                <div className="flex items-center justify-between">
                  <h2 className="text-lg font-semibold">{tier.name}</h2>
                  {tier.popular && (
                    <span className="rounded-full bg-[var(--accent-soft)] px-2.5 py-0.5 text-xs font-medium text-[var(--accent)]">
                      Most popular
                    </span>
                  )}
                </div>
                <p className="mt-1 text-xs text-[var(--text-secondary)]">{tier.desc}</p>
                <p className="mt-5 text-3xl font-bold">
                  {yearly ? tier.yearly : tier.monthly}
                  <span className="text-sm font-normal text-[var(--text-secondary)]">/mo</span>
                </p>
                <ul className="mt-6 space-y-2.5 text-sm">
                  {tier.features.map((feat) => (
                    <li key={feat} className="flex items-start gap-2">
                      <Check className="mt-0.5 h-4 w-4 shrink-0 text-[var(--accent)]" />
                      <span>{feat}</span>
                    </li>
                  ))}
                </ul>
              </div>
              <Link
                href="/register"
                className={`sf-pill-btn mt-8 block py-2.5 text-center text-sm font-semibold ${
                  tier.popular
                    ? "bg-[var(--accent)] text-white hover:bg-[var(--accent-hover)]"
                    : "border border-[var(--border)] bg-[var(--bg)] hover:bg-[var(--surface-muted)]"
                }`}
              >
                {tier.cta}
              </Link>
            </div>
          ))}
        </div>
      </main>
      <PublicFooter />
    </div>
  );
}
