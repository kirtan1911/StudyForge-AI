"use client";

import { useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  ArrowLeft,
  CheckCircle2,
  Clock,
  Globe,
  Lock,
  Play,
  Scissors,
  Sparkles,
} from "lucide-react";
import { apiRequest, formatDurationSeconds } from "@/shared/lib/api";
import { CardSkeleton } from "@/shared/components/Skeletons";

interface CourseDetail {
  id: string;
  title: string;
  description: string;
  difficulty: string;
  language: string;
  learning_goal: string;
  category: string;
  estimated_total_minutes: number;
  remaining_minutes: number;
  visibility: string;
  total_lessons: number;
  completed_lessons: number;
  progress_percent: number;
  source: {
    source_type: string;
    source_url: string | null;
    author_or_channel: string | null;
    transcript_available: boolean;
  } | null;
  placement_test: {
    id: string;
    total_questions: number;
    completed: boolean;
    score_percent: number | null;
    skipped_count: number;
  } | null;
  modules: Array<{
    id: string;
    order_index: number;
    title: string;
    description: string;
    estimated_minutes: number;
    lessons: Array<{
      id: string;
      order_index: number;
      title: string;
      summary: string;
      estimated_minutes: number;
      source_start_sec: number | null;
      status: string;
    }>;
  }>;
}

interface PlacementData {
  id: string;
  title: string;
  instructions: string;
  questions: Array<{
    id: string;
    order_index: number;
    question_text: string;
    options: string[];
  }>;
}

export default function CourseDetailPage() {
  const { courseId } = useParams<{ courseId: string }>();
  const queryClient = useQueryClient();
  const [showPlacement, setShowPlacement] = useState(false);
  const [placementAnswers, setPlacementAnswers] = useState<Record<string, number>>({});
  const [placementResult, setPlacementResult] = useState<{
    score_percent: number;
    strong_concepts: string[];
    weak_concepts: string[];
    skipped_lesson_ids: string[];
    saved_minutes: number;
  } | null>(null);

  const { data: course, isLoading, isError, refetch } = useQuery({
    queryKey: ["course-detail", courseId],
    queryFn: () => apiRequest<CourseDetail>(`/courses/${courseId}`),
  });

  const { data: placement } = useQuery({
    queryKey: ["placement-test", courseId],
    queryFn: () => apiRequest<PlacementData>(`/placement-tests/course/${courseId}`),
    enabled: showPlacement,
  });

  const submitPlacement = async () => {
    if (!placement) return;
    try {
      const res = await apiRequest<NonNullable<typeof placementResult>>(
        `/placement-tests/${placement.id}/submit`,
        {
          method: "POST",
          body: JSON.stringify({ answers: placementAnswers }),
        }
      );
      setPlacementResult(res);
      toast.success(`Diagnostic complete! Saved ${res.saved_minutes} minutes.`);
      queryClient.invalidateQueries({ queryKey: ["course-detail", courseId] });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Could not submit diagnostic");
    }
  };

  const togglePublish = async () => {
    if (!course) return;
    try {
      if (course.visibility === "public") {
        await apiRequest(`/community/unpublish/${course.id}`, { method: "POST" });
        toast.success("Course set to private");
      } else {
        await apiRequest(`/community/publish/${course.id}`, {
          method: "POST",
          body: JSON.stringify({ category: course.category || "Programming & AI", tags: [] }),
        });
        toast.success("Course published to Community");
      }
      queryClient.invalidateQueries({ queryKey: ["course-detail", courseId] });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Action failed");
    }
  };

  if (isLoading) return <CardSkeleton count={3} />;
  if (isError || !course) {
    return (
      <div className="sf-card p-8 text-center">
        <p className="text-sm text-[var(--error-fg)]">Could not load course syllabus.</p>
        <button type="button" onClick={() => refetch()} className="sf-pill-btn mt-4 bg-[var(--accent)] px-4 py-2 text-xs text-white">
          Retry
        </button>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <Link href="/dashboard/courses" className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)]">
        <ArrowLeft className="h-3.5 w-3.5" /> Back to Courses
      </Link>

      {/* Course Header */}
      <section className="sf-card p-6 sm:p-8">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="rounded-full bg-[var(--accent-soft)] px-3 py-1 font-medium capitalize text-[var(--accent)]">
              {course.difficulty}
            </span>
            <span className="inline-flex items-center gap-1 text-[var(--text-secondary)]">
              <Clock className="h-3.5 w-3.5" /> {course.remaining_minutes}m remaining of {course.estimated_total_minutes}m
            </span>
            <span>
              · {course.total_lessons} {course.total_lessons === 1 ? "lesson" : "lessons"}
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {(course.source?.source_type === "youtube_video" ||
              course.source?.source_type === "youtube_playlist") && (
              <Link
                href={`/dashboard/clips?courseId=${course.id}`}
                className="inline-flex items-center gap-1.5 rounded-full border border-[var(--accent)]/40 bg-[var(--accent-soft)] px-3.5 py-1.5 text-xs font-medium text-[var(--accent)] hover:opacity-90"
              >
                <Scissors className="h-3.5 w-3.5" /> Study Video Clips
              </Link>
            )}
            <button
              type="button"
              onClick={togglePublish}
              className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border)] px-3.5 py-1.5 text-xs font-medium hover:bg-[var(--surface-muted)]"
            >
              {course.visibility === "public" ? (
                <>
                  <Globe className="h-3.5 w-3.5 text-[var(--success-fg)]" /> Public in Community
                </>
              ) : (
                <>
                  <Lock className="h-3.5 w-3.5" /> Private · Publish
                </>
              )}
            </button>
          </div>
        </div>

        <h1 className="mt-4 text-2xl font-bold tracking-tight sm:text-3xl">{course.title}</h1>
        {course.description && (
          <p className="mt-2 text-sm leading-relaxed text-[var(--text-secondary)]">
            {course.description}
          </p>
        )}

        <div className="mt-5">
          <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
            <span>
              {course.completed_lessons} of {course.total_lessons} lessons completed or skipped
            </span>
            <span className="font-mono font-semibold text-[var(--accent)]">{course.progress_percent}%</span>
          </div>
          <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-[var(--surface-muted)]">
            <div className="h-full rounded-full bg-[var(--accent)]" style={{ width: `${course.progress_percent}%` }} />
          </div>
        </div>
      </section>

      {/* Placement Test Callout */}
      {course.placement_test && (
        <section className="sf-card border-[var(--accent)]/40 bg-[var(--accent-soft)]/40 p-5">
          <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
            <div>
              <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[var(--accent)]">
                <Sparkles className="h-3.5 w-3.5" /> Placement Diagnostic
              </span>
              <p className="mt-1 text-sm font-medium">
                {course.placement_test.completed
                  ? `Score: ${course.placement_test.score_percent}% · Skipped ${course.placement_test.skipped_count} mastered lesson(s)`
                  : "Already know some of this topic? Take a 2-minute placement test to skip lessons you know."}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setShowPlacement((v) => !v)}
              className="sf-pill-btn shrink-0 bg-[var(--accent)] px-4 py-2 text-xs font-semibold text-white"
            >
              {showPlacement ? "Hide Diagnostic" : course.placement_test.completed ? "Retake Diagnostic" : "Take Placement Test"}
            </button>
          </div>

          {showPlacement && placement && (
            <div className="mt-5 space-y-4 border-t border-[var(--border)] pt-5">
              {placement.questions.map((q) => (
                <div key={q.id} className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4">
                  <p className="text-sm font-medium">
                    {q.order_index}. {q.question_text}
                  </p>
                  <div className="mt-2.5 space-y-1.5">
                    {q.options.map((opt, idx) => (
                      <label
                        key={idx}
                        className={`flex cursor-pointer items-center gap-2.5 rounded-lg border px-3 py-2 text-xs ${
                          placementAnswers[q.id] === idx
                            ? "border-[var(--accent)] bg-[var(--accent-soft)]/50"
                            : "border-[var(--border)]"
                        }`}
                      >
                        <input
                          type="radio"
                          name={`pt-${q.id}`}
                          checked={placementAnswers[q.id] === idx}
                          onChange={() =>
                            setPlacementAnswers((prev) => ({ ...prev, [q.id]: idx }))
                          }
                        />
                        <span>{opt}</span>
                      </label>
                    ))}
                  </div>
                </div>
              ))}
              <button
                type="button"
                onClick={submitPlacement}
                className="sf-pill-btn bg-[var(--accent)] px-5 py-2.5 text-xs font-semibold text-white"
              >
                Evaluate My Knowledge
              </button>

              {placementResult && (
                <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4 text-xs space-y-2">
                  <p className="font-semibold text-sm">
                    Placement Score: {placementResult.score_percent}% (Saved {placementResult.saved_minutes} min)
                  </p>
                  {placementResult.strong_concepts.length > 0 && (
                    <p className="text-[var(--success-fg)]">
                      Strong concepts: {placementResult.strong_concepts.join(", ")}
                    </p>
                  )}
                  {placementResult.weak_concepts.length > 0 && (
                    <p className="text-[var(--warning-fg)]">
                      Focus areas: {placementResult.weak_concepts.join(", ")}
                    </p>
                  )}
                </div>
              )}
            </div>
          )}
        </section>
      )}

      {/* Modules & Lessons */}
      <div className="space-y-4">
        {course.modules.map((mod) => (
          <section key={mod.id} className="sf-card p-6">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold">{mod.title}</h2>
              <span className="font-mono text-xs text-[var(--text-secondary)]">{mod.estimated_minutes} min</span>
            </div>
            {mod.description && (
              <p className="mt-1 text-xs text-[var(--text-secondary)]">{mod.description}</p>
            )}

            <div className="mt-4 space-y-2.5">
              {mod.lessons.map((lesson) => {
                const done = lesson.status === "completed" || lesson.status === "skipped_by_placement";
                return (
                  <Link
                    key={lesson.id}
                    href={`/dashboard/courses/${course.id}/lessons/${lesson.id}`}
                    className="flex items-center justify-between gap-4 rounded-xl border border-[var(--border)] bg-[var(--bg)] p-4 transition-colors hover:border-[var(--accent)]"
                  >
                    <div className="flex items-start gap-3">
                      <span
                        className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-xs font-semibold ${
                          done
                            ? "bg-[var(--success-bg)] text-[var(--success-fg)]"
                            : "bg-[var(--accent-soft)] text-[var(--accent)]"
                        }`}
                      >
                        {done ? <CheckCircle2 className="h-4 w-4" /> : lesson.order_index}
                      </span>
                      <div>
                        <p className="text-sm font-medium">{lesson.title}</p>
                        <p className="mt-0.5 line-clamp-1 text-xs text-[var(--text-secondary)]">
                          {lesson.summary}
                        </p>
                        {lesson.status === "skipped_by_placement" && (
                          <span className="mt-1 inline-block rounded-full bg-[var(--success-bg)] px-2 py-0.5 text-[10px] font-medium text-[var(--success-fg)]">
                            Skipped via placement test
                          </span>
                        )}
                      </div>
                    </div>
                    <div className="flex shrink-0 items-center gap-3 text-xs text-[var(--text-secondary)]">
                      {lesson.source_start_sec !== null && (
                        <span className="font-mono text-[var(--accent)]">
                          {formatDurationSeconds(lesson.source_start_sec)}
                        </span>
                      )}
                      <span className="font-mono">{lesson.estimated_minutes}m</span>
                      <Play className="h-4 w-4 text-[var(--accent)]" />
                    </div>
                  </Link>
                );
              })}
            </div>
          </section>
        ))}
      </div>
    </div>
  );
}
