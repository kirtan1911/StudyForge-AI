"use client";

import { useQuery } from "@tanstack/react-query";
import { BarChart3 } from "lucide-react";
import { apiRequest } from "@/shared/lib/api";

interface AnalyticsData {
  daily_study_minutes: Array<{ date: string; minutes: number }>;
  quiz_trend: Array<{ attempt_id: string; score_percent: number; submitted_at: string }>;
  weak_topics: Array<{ topic: string; misses: number }>;
  course_breakdown: Array<{
    course_id: string;
    title: string;
    completed_lessons: number;
    total_lessons: number;
    progress_percent: number;
  }>;
}

interface UsageData {
  total_tokens: number;
  total_requests: number;
}

export default function AnalyticsPage() {
  const { data, isLoading } = useQuery({
    queryKey: ["analytics-overview"],
    queryFn: () => apiRequest<AnalyticsData>("/analytics/overview"),
  });

  const { data: usage } = useQuery({
    queryKey: ["ai-usage"],
    queryFn: () => apiRequest<UsageData>("/usage/ai"),
  });

  if (isLoading || !data) {
    return <div className="sf-card h-64 animate-pulse" />;
  }

  const maxMin = Math.max(15, ...data.daily_study_minutes.map((d) => d.minutes));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Learning Analytics</h1>
          <p className="text-sm text-[var(--text-secondary)]">
            Real database-backed activity across study sessions, quizzes, and AI usage.
          </p>
        </div>
        {usage && (
          <div className="sf-card px-4 py-2 text-xs">
            AI Telemetry: <strong className="font-mono">{usage.total_tokens.toLocaleString()}</strong> tokens ({usage.total_requests} calls)
          </div>
        )}
      </div>

      {/* 7-Day Study Minutes */}
      <section className="sf-card p-6">
        <h2 className="flex items-center gap-2 text-base font-semibold">
          <BarChart3 className="h-4 w-4 text-[var(--accent)]" /> Last 7 Days Study Time (Minutes)
        </h2>
        <div className="mt-6 grid grid-cols-7 items-end gap-3 h-40">
          {data.daily_study_minutes.map((d) => {
            const pct = Math.round((d.minutes / maxMin) * 100);
            return (
              <div key={d.date} className="flex h-full flex-col items-center justify-end gap-2">
                <span className="font-mono text-[11px] text-[var(--text-secondary)]">{d.minutes}m</span>
                <div className="w-full max-w-[36px] flex-1 flex items-end">
                  <div
                    className="w-full rounded-t-lg bg-[var(--accent)] transition-all"
                    style={{ height: `${Math.max(6, pct)}%` }}
                  />
                </div>
                <span className="font-mono text-[10px] text-[var(--text-secondary)]">{d.date.slice(5)}</span>
              </div>
            );
          })}
        </div>
      </section>

      <div className="grid gap-6 md:grid-cols-2">
        <section className="sf-card p-6">
          <h2 className="text-base font-semibold">Course Completion Breakdown</h2>
          {data.course_breakdown.length === 0 ? (
            <p className="mt-3 text-xs text-[var(--text-secondary)]">No courses tracked yet.</p>
          ) : (
            <div className="mt-4 space-y-3">
              {data.course_breakdown.map((c) => (
                <div key={c.course_id}>
                  <div className="flex justify-between text-xs">
                    <span className="font-medium truncate">{c.title}</span>
                    <span className="font-mono text-[var(--text-secondary)]">
                      {c.completed_lessons}/{c.total_lessons} ({c.progress_percent}%)
                    </span>
                  </div>
                  <div className="mt-1 h-2 rounded-full bg-[var(--surface-muted)]">
                    <div className="h-full rounded-full bg-[var(--accent)]" style={{ width: `${c.progress_percent}%` }} />
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="sf-card p-6">
          <h2 className="text-base font-semibold">Topics Needing Revision</h2>
          {data.weak_topics.length === 0 ? (
            <p className="mt-3 text-xs text-[var(--text-secondary)]">
              No weak topics flagged yet — take lesson quizzes to identify focus areas.
            </p>
          ) : (
            <ul className="mt-4 space-y-2">
              {data.weak_topics.map((wt) => (
                <li
                  key={wt.topic}
                  className="flex items-center justify-between rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3.5 py-2.5 text-xs"
                >
                  <span className="font-medium">{wt.topic}</span>
                  <span className="rounded-full bg-[var(--warning-bg)] px-2.5 py-0.5 text-[var(--warning-fg)]">
                    {wt.misses} missed
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}
