"use client";

import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  ArrowRight,
  Award,
  BookOpen,
  CheckCircle2,
  Clock,
  Flame,
  PlusCircle,
  RotateCw,
  Sparkles,
} from "lucide-react";
import { apiRequest } from "@/shared/lib/api";
import { useAuth } from "@/shared/providers/AppProviders";
import { CardSkeleton } from "@/shared/components/Skeletons";

interface DashboardOverview {
  is_new_learner: boolean;
  today_iso: string;
  stats: {
    active_courses: number;
    completed_courses: number;
    total_learning_minutes: number;
    current_streak_days: number;
    lessons_completed: number;
    average_quiz_score: number | null;
  };
  continue_learning: {
    course_id: string;
    title: string;
    thumbnail_url?: string | null;
    progress_percent: number;
    last_lesson_id: string;
    last_lesson_title: string;
  } | null;
  todays_plan: {
    estimated_minutes: number;
    tasks: Array<{
      id: string;
      title: string;
      task_type: string;
      course_id?: string | null;
      lesson_id?: string | null;
      estimated_minutes: number;
      status: string;
    }>;
  };
  upcoming_reviews: {
    pending_count: number;
    concepts: Array<{ id: string; front_prompt: string }>;
  };
  recent_activity: Array<{ type: string; title: string; timestamp: string }>;
}

export default function DashboardOverviewPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["dashboard-overview"],
    queryFn: () => apiRequest<DashboardOverview>("/dashboard/overview"),
  });

  const toggleTask = async (taskId: string, currentStatus: string) => {
    const nextStatus = currentStatus === "completed" ? "pending" : "completed";
    try {
      await apiRequest(`/planner/tasks/${taskId}`, {
        method: "PATCH",
        body: JSON.stringify({ status: nextStatus }),
      });
      await queryClient.invalidateQueries({ queryKey: ["dashboard-overview"] });
      toast.success(nextStatus === "completed" ? "Task completed!" : "Task reopened");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Could not update task");
    }
  };

  if (isLoading) {
    return (
      <div className="space-y-6">
        <div className="h-24 animate-pulse rounded-2xl bg-[var(--surface)] border border-[var(--border)]" />
        <CardSkeleton count={6} />
      </div>
    );
  }

  if (isError || !data) {
    return (
      <div className="sf-card p-8 text-center">
        <p className="text-sm text-[var(--error-fg)]">Could not load your dashboard overview.</p>
        <button
          type="button"
          onClick={() => refetch()}
          className="sf-pill-btn mt-4 bg-[var(--accent)] px-5 py-2 text-sm font-medium text-white"
        >
          Retry
        </button>
      </div>
    );
  }

  const todayFormatted = new Date().toLocaleDateString(undefined, {
    weekday: "long",
    month: "long",
    day: "numeric",
  });

  return (
    <div className="space-y-8">
      {/* Welcome Banner */}
      <section className="sf-card flex flex-col justify-between gap-4 p-6 sm:flex-row sm:items-center">
        <div>
          <p className="text-xs font-medium uppercase tracking-wider text-[var(--text-secondary)]">
            {todayFormatted}
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight sm:text-3xl">
            Welcome back, {user?.full_name.split(" ")[0]}
          </h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            {data.is_new_learner
              ? "Ready to turn your first video, PDF, or article into a structured AI course?"
              : "Small consistent study blocks compound into real mastery."}
          </p>
        </div>

        {data.continue_learning ? (
          <Link
            href={`/dashboard/courses/${data.continue_learning.course_id}/lessons/${data.continue_learning.last_lesson_id}`}
            className="sf-pill-btn inline-flex shrink-0 items-center gap-2 bg-[var(--accent)] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[var(--accent-hover)]"
          >
            Continue Learning <ArrowRight className="h-4 w-4" />
          </Link>
        ) : (
          <Link
            href="/dashboard/create"
            className="sf-pill-btn inline-flex shrink-0 items-center gap-2 bg-[var(--accent)] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[var(--accent-hover)]"
          >
            <PlusCircle className="h-4 w-4" /> Create First Course
          </Link>
        )}
      </section>

      {/* Onboarding Empty State for New Users */}
      {data.is_new_learner ? (
        <section className="sf-card p-8 text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-[var(--accent-soft)] text-[var(--accent)]">
            <Sparkles className="h-6 w-6" />
          </div>
          <h2 className="mt-4 text-xl font-semibold">Your personal learning workspace is ready</h2>
          <p className="mx-auto mt-2 max-w-lg text-sm text-[var(--text-secondary)]">
            We never display fabricated metrics. Once you create a course or join one from the
            Community, your real study time, streak, quiz accuracy, and daily schedule will appear
            here.
          </p>
          <div className="mt-6 flex flex-wrap justify-center gap-3">
            <Link
              href="/dashboard/create"
              className="sf-pill-btn bg-[var(--accent)] px-5 py-2.5 text-sm font-semibold text-white"
            >
              Build Course from YouTube / PDF
            </Link>
            <Link
              href="/dashboard/community"
              className="sf-pill-btn border border-[var(--border)] bg-[var(--bg)] px-5 py-2.5 text-sm font-semibold"
            >
              Browse Community Courses
            </Link>
          </div>
        </section>
      ) : (
        <>
          {/* Real Learning Stats */}
          <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {[
              { label: "Active Courses", value: String(data.stats.active_courses), icon: BookOpen },
              { label: "Completed Courses", value: String(data.stats.completed_courses), icon: CheckCircle2 },
              { label: "Total Study Time", value: `${data.stats.total_learning_minutes} min`, icon: Clock },
              {
                label: "Current Streak",
                value: `${data.stats.current_streak_days} ${data.stats.current_streak_days === 1 ? "day" : "days"}`,
                icon: Flame,
              },
              { label: "Lessons Completed", value: String(data.stats.lessons_completed), icon: Sparkles },
              {
                label: "Average Quiz Score",
                value: data.stats.average_quiz_score !== null ? `${data.stats.average_quiz_score}%` : "No attempts yet",
                icon: Award,
              },
            ].map((stat) => {
              const Icon = stat.icon;
              return (
                <div key={stat.label} className="sf-card flex items-center justify-between p-5">
                  <div>
                    <p className="text-xs font-medium text-[var(--text-secondary)]">{stat.label}</p>
                    <p className="mt-1 text-2xl font-bold">{stat.value}</p>
                  </div>
                  <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-[var(--accent-soft)] text-[var(--accent)]">
                    <Icon className="h-5 w-5" />
                  </span>
                </div>
              );
            })}
          </section>

          <div className="grid gap-6 lg:grid-cols-3">
            {/* Continue Learning + Today's Plan */}
            <div className="space-y-6 lg:col-span-2">
              {data.continue_learning && (
                <section className="sf-card p-6">
                  <div className="flex items-center justify-between">
                    <h2 className="text-base font-semibold">Continue Learning</h2>
                    <span className="font-mono text-xs text-[var(--accent)]">
                      {data.continue_learning.progress_percent}% complete
                    </span>
                  </div>
                  <div className="mt-4 flex flex-col justify-between gap-4 rounded-xl border border-[var(--border)] bg-[var(--bg)] p-4 sm:flex-row sm:items-center">
                    <div>
                      <h3 className="font-semibold">{data.continue_learning.title}</h3>
                      <p className="mt-1 text-xs text-[var(--text-secondary)]">
                        Next lesson: {data.continue_learning.last_lesson_title}
                      </p>
                      <div className="mt-3 h-2 w-56 overflow-hidden rounded-full bg-[var(--border)]">
                        <div
                          className="h-full rounded-full bg-[var(--accent)]"
                          style={{ width: `${data.continue_learning.progress_percent}%` }}
                        />
                      </div>
                    </div>
                    <Link
                      href={`/dashboard/courses/${data.continue_learning.course_id}/lessons/${data.continue_learning.last_lesson_id}`}
                      className="sf-pill-btn shrink-0 bg-[var(--accent)] px-4 py-2 text-xs font-semibold text-white"
                    >
                      Resume Lesson
                    </Link>
                  </div>
                </section>
              )}

              {/* Today's Learning Plan */}
              <section className="sf-card p-6">
                <div className="flex items-center justify-between">
                  <div>
                    <h2 className="text-base font-semibold">Today&apos;s Learning Plan</h2>
                    <p className="text-xs text-[var(--text-secondary)]">
                      Estimated time: {data.todays_plan.estimated_minutes} min
                    </p>
                  </div>
                  <Link href="/dashboard/planner" className="text-xs font-medium text-[var(--accent)] hover:underline">
                    Open planner →
                  </Link>
                </div>

                {data.todays_plan.tasks.length === 0 ? (
                  <div className="mt-4 rounded-xl border border-dashed border-[var(--border)] p-5 text-center text-sm text-[var(--text-secondary)]">
                    No tasks scheduled for today.{" "}
                    <Link href="/dashboard/planner" className="font-medium text-[var(--accent)] underline">
                      Generate your study schedule
                    </Link>
                  </div>
                ) : (
                  <ul className="mt-4 space-y-2.5">
                    {data.todays_plan.tasks.map((task) => (
                      <li
                        key={task.id}
                        className="flex items-center justify-between rounded-xl border border-[var(--border)] bg-[var(--bg)] px-4 py-3"
                      >
                        <button
                          type="button"
                          onClick={() => toggleTask(task.id, task.status)}
                          className="flex items-center gap-3 text-left text-sm"
                        >
                          <CheckCircle2
                            className={`h-4 w-4 shrink-0 ${
                              task.status === "completed"
                                ? "text-[var(--success-fg)]"
                                : "text-[var(--text-secondary)]"
                            }`}
                          />
                          <span className={task.status === "completed" ? "line-through text-[var(--text-secondary)]" : ""}>
                            {task.title}
                          </span>
                        </button>
                        <span className="font-mono text-xs text-[var(--text-secondary)]">
                          {task.estimated_minutes}m
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            </div>

            {/* Upcoming Reviews & Recent Activity */}
            <div className="space-y-6">
              <section className="sf-card p-6">
                <div className="flex items-center justify-between">
                  <h2 className="text-base font-semibold">Upcoming Reviews</h2>
                  <span className="rounded-full bg-[var(--accent-soft)] px-2.5 py-0.5 text-xs font-medium text-[var(--accent)]">
                    {data.upcoming_reviews.pending_count} due
                  </span>
                </div>
                {data.upcoming_reviews.concepts.length === 0 ? (
                  <p className="mt-3 text-xs text-[var(--text-secondary)]">
                    All caught up! No flashcards due right now.
                  </p>
                ) : (
                  <ul className="mt-3 space-y-2 text-xs text-[var(--text-secondary)]">
                    {data.upcoming_reviews.concepts.map((c) => (
                      <li key={c.id} className="truncate rounded-lg bg-[var(--bg)] px-3 py-2 border border-[var(--border)]">
                        {c.front_prompt}
                      </li>
                    ))}
                  </ul>
                )}
                <Link
                  href="/dashboard/reviews"
                  className="sf-pill-btn mt-4 inline-flex w-full items-center justify-center gap-1.5 border border-[var(--border)] py-2 text-xs font-semibold hover:bg-[var(--surface-muted)]"
                >
                  <RotateCw className="h-3.5 w-3.5" /> Start Review
                </Link>
              </section>

              <section className="sf-card p-6">
                <h2 className="text-base font-semibold">Recent Activity</h2>
                {data.recent_activity.length === 0 ? (
                  <p className="mt-3 text-xs text-[var(--text-secondary)]">No recorded activity yet.</p>
                ) : (
                  <ul className="mt-3 space-y-2.5">
                    {data.recent_activity.map((act, i) => (
                      <li key={i} className="border-l-2 border-[var(--accent)] pl-3 text-xs">
                        <p className="font-medium">{act.title}</p>
                        <p className="text-[var(--text-secondary)]">
                          {new Date(act.timestamp).toLocaleString()}
                        </p>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
