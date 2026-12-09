"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { CalendarDays, CheckCircle2, Clock } from "lucide-react";
import { ApiError, apiRequest } from "@/shared/lib/api";

interface PlannerData {
  plans: Array<{
    id: string;
    title: string;
    course_title: string;
    daily_minutes: number;
    estimated_completion_date: string | null;
    preferred_days: string[];
  }>;
  tasks: Array<{
    id: string;
    title: string;
    course_title: string;
    task_type: string;
    scheduled_date: string;
    estimated_minutes: number;
    status: string;
  }>;
}

const DAYS = [
  { id: "mon", label: "Mon" },
  { id: "tue", label: "Tue" },
  { id: "wed", label: "Wed" },
  { id: "thu", label: "Thu" },
  { id: "fri", label: "Fri" },
  { id: "sat", label: "Sat" },
  { id: "sun", label: "Sun" },
];

export default function StudyPlannerPage() {
  const queryClient = useQueryClient();
  const [dailyMinutes, setDailyMinutes] = useState<30 | 60 | 90 | 120>(60);
  const [goal, setGoal] = useState("Complete lessons steadily");
  const [preferredDays, setPreferredDays] = useState<string[]>(["mon", "tue", "wed", "thu", "fri"]);
  const [submitting, setSubmitting] = useState(false);

  const { data, isLoading } = useQuery({
    queryKey: ["planner-overview"],
    queryFn: () => apiRequest<PlannerData>("/planner"),
  });

  const generatePlan = async (confirmOverwrite = false) => {
    setSubmitting(true);
    try {
      const res = await apiRequest<{ scheduled_lessons: number; estimated_completion_date: string }>(
        "/planner/generate",
        {
          method: "POST",
          body: JSON.stringify({
            title: "My Study Schedule",
            daily_minutes: dailyMinutes,
            learning_goal: goal,
            preferred_days: preferredDays,
            confirm_overwrite: confirmOverwrite,
          }),
        }
      );
      toast.success(
        `Scheduled ${res.scheduled_lessons} lesson(s). Est. finish: ${res.estimated_completion_date}`
      );
      queryClient.invalidateQueries({ queryKey: ["planner-overview"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-overview"] });
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        if (window.confirm("You already have an active study plan. Replace pending tasks with this new schedule?")) {
          await generatePlan(true);
          return;
        }
      } else {
        toast.error(err instanceof Error ? err.message : "Could not generate plan");
      }
    } finally {
      setSubmitting(false);
    }
  };

  const updateTask = async (taskId: string, patch: { status?: string; scheduled_date?: string }) => {
    try {
      await apiRequest(`/planner/tasks/${taskId}`, {
        method: "PATCH",
        body: JSON.stringify(patch),
      });
      queryClient.invalidateQueries({ queryKey: ["planner-overview"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-overview"] });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to update task");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Daily Study Planner</h1>
        <p className="text-sm text-[var(--text-secondary)]">
          Distribute pending lessons, quizzes, and reviews across your week.
        </p>
      </div>

      {/* Generator Controls */}
      <section className="sf-card p-6">
        <h2 className="text-base font-semibold">Generate or Update Schedule</h2>
        <div className="mt-4 grid gap-4 md:grid-cols-3">
          <div>
            <label className="block text-xs font-medium text-[var(--text-secondary)]">
              Daily Study Duration
            </label>
            <div className="mt-2 flex flex-wrap gap-2">
              {([30, 60, 90, 120] as const).map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => setDailyMinutes(m)}
                  className={`rounded-full px-3 py-1.5 text-xs font-medium ${
                    dailyMinutes === m
                      ? "bg-[var(--accent)] text-white"
                      : "border border-[var(--border)] bg-[var(--bg)]"
                  }`}
                >
                  {m}m
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-[var(--text-secondary)]">
              Preferred Study Days
            </label>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {DAYS.map((d) => {
                const active = preferredDays.includes(d.id);
                return (
                  <button
                    key={d.id}
                    type="button"
                    onClick={() =>
                      setPreferredDays((prev) =>
                        active ? prev.filter((x) => x !== d.id) : [...prev, d.id]
                      )
                    }
                    className={`rounded-lg px-2.5 py-1 text-xs font-medium ${
                      active
                        ? "bg-[var(--accent-soft)] text-[var(--accent)] border border-[var(--accent)]"
                        : "border border-[var(--border)] bg-[var(--bg)] text-[var(--text-secondary)]"
                    }`}
                  >
                    {d.label}
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-[var(--text-secondary)]">
              Goal Focus
            </label>
            <input
              type="text"
              value={goal}
              onChange={(e) => setGoal(e.target.value)}
              className="mt-2 w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-xs outline-none focus:border-[var(--accent)]"
            />
          </div>
        </div>

        <button
          type="button"
          disabled={submitting}
          onClick={() => generatePlan(false)}
          className="sf-pill-btn mt-5 bg-[var(--accent)] px-5 py-2.5 text-xs font-semibold text-white hover:bg-[var(--accent-hover)] disabled:opacity-60"
        >
          {submitting ? "Scheduling..." : "Generate Personalized Study Plan"}
        </button>
      </section>

      {/* Active Plan Summary & Tasks */}
      {isLoading ? (
        <div className="sf-card h-48 animate-pulse" />
      ) : !data?.tasks.length ? (
        <div className="sf-card p-10 text-center">
          <CalendarDays className="mx-auto h-10 w-10 text-[var(--accent)]" />
          <p className="mt-3 font-semibold">No scheduled study tasks yet</p>
          <p className="mt-1 text-xs text-[var(--text-secondary)]">
            Generate a course first, then click &ldquo;Generate Personalized Study Plan&rdquo; above.
          </p>
        </div>
      ) : (
        <section className="sf-card p-6">
          <div className="flex flex-wrap items-center justify-between gap-2 pb-4 border-b border-[var(--border)]">
            <div>
              <h2 className="text-base font-semibold">{data.plans[0]?.title || "Active Schedule"}</h2>
              {data.plans[0]?.estimated_completion_date && (
                <p className="text-xs text-[var(--text-secondary)]">
                  Estimated completion: {data.plans[0].estimated_completion_date} ·{" "}
                  {data.plans[0].daily_minutes} min/day
                </p>
              )}
            </div>
          </div>

          <div className="mt-4 space-y-2.5">
            {data.tasks.map((task) => (
              <div
                key={task.id}
                className="flex flex-col justify-between gap-3 rounded-xl border border-[var(--border)] bg-[var(--bg)] px-4 py-3 sm:flex-row sm:items-center"
              >
                <button
                  type="button"
                  onClick={() =>
                    updateTask(task.id, {
                      status: task.status === "completed" ? "pending" : "completed",
                    })
                  }
                  className="flex items-center gap-3 text-left text-sm"
                >
                  <CheckCircle2
                    className={`h-4 w-4 shrink-0 ${
                      task.status === "completed"
                        ? "text-[var(--success-fg)]"
                        : "text-[var(--text-secondary)]"
                    }`}
                  />
                  <div>
                    <p className={task.status === "completed" ? "line-through text-[var(--text-secondary)]" : "font-medium"}>
                      {task.title}
                    </p>
                    <p className="text-xs text-[var(--text-secondary)]">
                      {task.course_title || task.task_type}
                    </p>
                  </div>
                </button>

                <div className="flex items-center gap-3">
                  <span className="inline-flex items-center gap-1 font-mono text-xs text-[var(--text-secondary)]">
                    <Clock className="h-3.5 w-3.5" /> {task.estimated_minutes}m
                  </span>
                  <input
                    type="date"
                    value={task.scheduled_date}
                    onChange={(e) => updateTask(task.id, { scheduled_date: e.target.value })}
                    aria-label={`Reschedule ${task.title}`}
                    className="rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1 text-xs"
                  />
                </div>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
