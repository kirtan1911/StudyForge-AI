"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  ArrowLeft,
  ArrowRight,
  Bot,
  CheckCircle2,
  Clock,
  FileText,
  HelpCircle,
  Loader2,
  Pin,
  RotateCcw,
  Send,
  Video,
} from "lucide-react";
import { apiRequest, formatDurationSeconds } from "@/shared/lib/api";

interface LessonDetail {
  id: string;
  course_id: string;
  course_title: string;
  order_index: number;
  title: string;
  summary: string;
  estimated_minutes: number;
  source_start_sec: number | null;
  source_reference: string | null;
  source: {
    source_type: string;
    source_url: string | null;
    external_id: string | null;
    author_or_channel: string | null;
  };
  content: {
    learning_objectives: string[];
    simple_explanation: string;
    detailed_explanation: string;
    examples: string[];
    key_takeaways: string[];
  };
  concepts: Array<{ id: string; name: string; definition: string; importance_level: string }>;
  quiz_id: string | null;
  progress: { status: string; progress_percent: number; last_position_sec: number };
  previous_lesson: { id: string; title: string } | null;
  next_lesson: { id: string; title: string } | null;
  notes: Array<{
    id: string;
    note_type: string;
    title: string;
    content: string;
    is_pinned: boolean;
  }>;
  timestamp_notes: Array<{
    id: string;
    timestamp_sec: number;
    label: string;
    content: string;
  }>;
}

interface QuizData {
  id: string;
  title: string;
  questions: Array<{
    id: string;
    order_index: number;
    question_type: string;
    prompt: string;
    options: string[] | null;
  }>;
}

interface QuizResult {
  score_percent: number;
  passed: boolean;
  correct_count: number;
  total_questions: number;
  weak_topics: string[];
  results: Array<{
    question_id: string;
    prompt: string;
    user_answer: string;
    correct_answer: string;
    is_correct: boolean;
    explanation: string;
    feedback: string;
    source_timestamp_sec: number | null;
  }>;
}

interface TutorMessage {
  id: string;
  role: string;
  content: string;
  citations: Array<{ source_label: string; timestamp_sec: number | null; snippet: string }>;
}

function renderFormattedText(text: string) {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <strong key={idx} className="font-semibold text-[var(--text-primary)]">
          {part.slice(2, -2)}
        </strong>
      );
    }
    return <span key={idx}>{part}</span>;
  });
}

export default function LessonPlayerPage() {
  const { courseId, lessonId } = useParams<{ courseId: string; lessonId: string }>();
  const queryClient = useQueryClient();

  const [viewMode, setViewMode] = useState<"article" | "video">("article");
  const [videoStartSec, setVideoStartSec] = useState<number>(0);

  // Personal note with debounced autosave
  const [activeNoteId, setActiveNoteId] = useState<string | null>(null);
  const [noteTitle, setNoteTitle] = useState("Lesson Study Note");
  const [noteBody, setNoteBody] = useState("");
  const [saveState, setSaveState] = useState<"idle" | "saving" | "saved">("idle");

  // Timestamp note form
  const [tsSecInput, setTsSecInput] = useState("0");
  const [tsText, setTsText] = useState("");

  // Quiz state
  const [activeTab, setActiveTab] = useState<"lesson" | "quiz" | "tutor">("lesson");
  const [qIdx, setQIdx] = useState(0);
  const [quizAnswers, setQuizAnswers] = useState<Record<string, string>>({});
  const [quizResult, setQuizResult] = useState<QuizResult | null>(null);
  const [quizSubmitting, setQuizSubmitting] = useState(false);

  // AI Tutor state
  const [tutorConvId, setTutorConvId] = useState<string | null>(null);
  const [tutorMessages, setTutorMessages] = useState<TutorMessage[]>([]);
  const [tutorPrompt, setTutorPrompt] = useState("");
  const [tutorSending, setTutorSending] = useState(false);

  const { data: lesson, isLoading } = useQuery({
    queryKey: ["lesson-detail", lessonId],
    queryFn: () => apiRequest<LessonDetail>(`/lessons/${lessonId}`),
  });

  const { data: quiz } = useQuery({
    queryKey: ["lesson-quiz", lessonId],
    queryFn: () => apiRequest<QuizData>(`/quizzes/lesson/${lessonId}`),
    enabled: activeTab === "quiz",
  });

  useEffect(() => {
    if (lesson) {
      setVideoStartSec(lesson.source_start_sec || 0);
      const personal = lesson.notes.find((n) => n.note_type === "personal");
      if (personal) {
        setActiveNoteId(personal.id);
        setNoteTitle(personal.title);
        setNoteBody(personal.content);
      } else {
        setActiveNoteId(null);
        setNoteTitle(`${lesson.title} — My Notes`);
        setNoteBody("");
      }
      if (lesson.source.external_id && lesson.source.source_type.startsWith("youtube")) {
        setViewMode("video");
      }
    }
  }, [lesson]);

  useEffect(() => {
    apiRequest<{ conversation_id: string | null; messages: TutorMessage[] }>(
      `/tutor/course/${courseId}?lesson_id=${lessonId}`
    )
      .then((res) => {
        setTutorConvId(res.conversation_id);
        setTutorMessages(res.messages);
      })
      .catch(() => {});
  }, [courseId, lessonId]);

  // Debounced note autosave
  useEffect(() => {
    if (!lesson || !noteBody.trim()) return;
    setSaveState("saving");
    const timer = setTimeout(async () => {
      try {
        if (activeNoteId) {
          await apiRequest(`/notes/${activeNoteId}`, {
            method: "PATCH",
            body: JSON.stringify({ title: noteTitle, content: noteBody }),
          });
        } else {
          const created = await apiRequest<{ id: string }>("/notes", {
            method: "POST",
            body: JSON.stringify({
              course_id: courseId,
              lesson_id: lessonId,
              note_type: "personal",
              title: noteTitle,
              content: noteBody,
            }),
          });
          setActiveNoteId(created.id);
        }
        setSaveState("saved");
      } catch {
        setSaveState("idle");
      }
    }, 900);
    return () => clearTimeout(timer);
  }, [noteBody, noteTitle, activeNoteId, courseId, lessonId, lesson]);

  const markComplete = async () => {
    if (!lesson) return;
    const isDone = lesson.progress.status === "completed";
    try {
      await apiRequest(`/lessons/${lesson.id}/progress`, {
        method: "POST",
        body: JSON.stringify({
          status: isDone ? "in_progress" : "completed",
          progress_percent: isDone ? 50 : 100,
          study_seconds: isDone ? 0 : lesson.estimated_minutes * 60,
        }),
      });
      toast.success(isDone ? "Marked in progress" : "Lesson completed!");
      queryClient.invalidateQueries({ queryKey: ["lesson-detail", lessonId] });
      queryClient.invalidateQueries({ queryKey: ["course-detail", courseId] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-overview"] });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Could not update progress");
    }
  };

  const addTimestampNote = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!tsText.trim()) return;
    try {
      await apiRequest("/notes/timestamps", {
        method: "POST",
        body: JSON.stringify({
          course_id: courseId,
          lesson_id: lessonId,
          timestamp_sec: Math.max(0, Number(tsSecInput) || 0),
          label: formatDurationSeconds(Math.max(0, Number(tsSecInput) || 0)),
          content: tsText.trim(),
        }),
      });
      setTsText("");
      toast.success("Timestamp note pinned");
      queryClient.invalidateQueries({ queryKey: ["lesson-detail", lessonId] });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to save timestamp note");
    }
  };

  const submitQuiz = async () => {
    if (!quiz) return;
    setQuizSubmitting(true);
    try {
      const res = await apiRequest<QuizResult>(`/quizzes/${quiz.id}/submit`, {
        method: "POST",
        body: JSON.stringify({ answers: quizAnswers, duration_seconds: 90 }),
      });
      setQuizResult(res);
      toast.success(`Quiz graded: ${res.score_percent}%`);
      queryClient.invalidateQueries({ queryKey: ["dashboard-overview"] });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Quiz submission failed");
    } finally {
      setQuizSubmitting(false);
    }
  };

  const sendTutorMessage = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!tutorPrompt.trim()) return;
    const msg = tutorPrompt.trim();
    setTutorPrompt("");
    setTutorMessages((prev) => [
      ...prev,
      { id: `local-${Date.now()}`, role: "user", content: msg, citations: [] },
    ]);
    setTutorSending(true);
    try {
      const res = await apiRequest<{ conversation_id: string; message: TutorMessage }>("/tutor/ask", {
        method: "POST",
        body: JSON.stringify({
          course_id: courseId,
          lesson_id: lessonId,
          conversation_id: tutorConvId,
          message: msg,
        }),
      });
      setTutorConvId(res.conversation_id);
      setTutorMessages((prev) => [...prev, res.message]);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Tutor unavailable");
    } finally {
      setTutorSending(false);
    }
  };

  if (isLoading || !lesson) {
    return (
      <div className="mx-auto max-w-5xl space-y-4">
        <div className="h-12 animate-pulse rounded-xl bg-[var(--surface)]" />
        <div className="h-96 animate-pulse rounded-2xl bg-[var(--surface)]" />
      </div>
    );
  }

  const currentQuestion = quiz?.questions[qIdx];

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      {/* Top Breadcrumb & Controls */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          href={`/dashboard/courses/${courseId}`}
          className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> {lesson.course_title}
        </Link>

        <div className="flex items-center gap-2">
          <div className="inline-flex rounded-full border border-[var(--border)] bg-[var(--surface)] p-1 text-xs">
            {[
              { id: "lesson" as const, label: "Lesson", icon: FileText },
              { id: "quiz" as const, label: "Quiz", icon: HelpCircle },
              { id: "tutor" as const, label: "AI Tutor", icon: Bot },
            ].map((t) => {
              const Icon = t.icon;
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setActiveTab(t.id)}
                  className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1 font-medium ${
                    activeTab === t.id ? "bg-[var(--accent)] text-white" : "text-[var(--text-secondary)]"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" /> {t.label}
                </button>
              );
            })}
          </div>

          <button
            type="button"
            onClick={markComplete}
            className={`sf-pill-btn inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold ${
              lesson.progress.status === "completed"
                ? "bg-[var(--success-bg)] text-[var(--success-fg)]"
                : "bg-[var(--accent)] text-white"
            }`}
          >
            <CheckCircle2 className="h-3.5 w-3.5" />
            {lesson.progress.status === "completed" ? "Completed" : "Mark Complete"}
          </button>
        </div>
      </div>

      {/* Main Content */}
      {activeTab === "lesson" && (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="space-y-6 lg:col-span-2">
            <div className="sf-card p-6 sm:p-8">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-xs text-[var(--text-secondary)]">
                  <Clock className="h-3.5 w-3.5" /> Lesson {lesson.order_index} · {lesson.estimated_minutes} min
                </span>
                {lesson.source.external_id && (
                  <div className="inline-flex rounded-full border border-[var(--border)] p-0.5 text-xs">
                    <button
                      type="button"
                      onClick={() => setViewMode("video")}
                      className={`inline-flex items-center gap-1 rounded-full px-3 py-1 ${
                        viewMode === "video" ? "bg-[var(--accent)] text-white" : ""
                      }`}
                    >
                      <Video className="h-3 w-3" /> Video
                    </button>
                    <button
                      type="button"
                      onClick={() => setViewMode("article")}
                      className={`inline-flex items-center gap-1 rounded-full px-3 py-1 ${
                        viewMode === "article" ? "bg-[var(--accent)] text-white" : ""
                      }`}
                    >
                      <FileText className="h-3 w-3" /> Article
                    </button>
                  </div>
                )}
              </div>

              <h1 className="mt-3 text-2xl font-bold tracking-tight">{lesson.title}</h1>
              <p className="mt-2 text-sm text-[var(--text-secondary)]">{lesson.summary}</p>

              {viewMode === "video" && lesson.source.external_id && (
                <div className="mt-5 space-y-2">
                  <div className="relative aspect-video overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--surface-muted)]">
                    <iframe
                      key={videoStartSec}
                      title={lesson.title}
                      src={`https://www.youtube-nocookie.com/embed/${lesson.source.external_id}?start=${videoStartSec}`}
                      className="h-full w-full border-0"
                      allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
                      allowFullScreen
                    />
                  </div>
                  {lesson.source.source_url && (
                    <a
                      href={`${lesson.source.source_url}&t=${videoStartSec}s`}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-block text-xs text-[var(--accent)] hover:underline"
                    >
                      Open source video on YouTube ↗
                    </a>
                  )}
                </div>
              )}

              <div className="mt-6 space-y-6 text-sm leading-relaxed">
                <div>
                  <h2 className="text-base font-semibold">Learning Objectives</h2>
                  <ul className="mt-2 list-disc space-y-1 pl-5 text-[var(--text-secondary)]">
                    {lesson.content.learning_objectives.map((obj, i) => (
                      <li key={i}>{obj}</li>
                    ))}
                  </ul>
                </div>

                <div>
                  <h2 className="text-base font-semibold">Simple Explanation</h2>
                  <p className="mt-1.5 text-[var(--text-secondary)]">{lesson.content.simple_explanation}</p>
                </div>

                <div>
                  <h2 className="text-base font-semibold">Detailed Walkthrough</h2>
                  <p className="mt-1.5 whitespace-pre-line text-[var(--text-secondary)]">
                    {lesson.content.detailed_explanation}
                  </p>
                </div>

                {lesson.content.examples.length > 0 && (
                  <div className="rounded-xl border border-[var(--border)] bg-[var(--bg)] p-4">
                    <h2 className="text-sm font-semibold">Examples</h2>
                    <ul className="mt-2 space-y-1.5 text-xs text-[var(--text-secondary)]">
                      {lesson.content.examples.map((ex, i) => (
                        <li key={i}>• {ex}</li>
                      ))}
                    </ul>
                  </div>
                )}

                <div>
                  <h2 className="text-base font-semibold">Key Takeaways</h2>
                  <ul className="mt-2 space-y-1.5 text-[var(--text-secondary)]">
                    {lesson.content.key_takeaways.map((tk, i) => (
                      <li key={i} className="flex items-start gap-2">
                        <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[var(--accent)]" />
                        <span>{tk}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            </div>

            {/* Prev / Next */}
            <div className="flex items-center justify-between gap-4">
              {lesson.previous_lesson ? (
                <Link
                  href={`/dashboard/courses/${courseId}/lessons/${lesson.previous_lesson.id}`}
                  className="sf-card flex items-center gap-2 px-4 py-3 text-xs font-medium hover:border-[var(--accent)]"
                >
                  <ArrowLeft className="h-4 w-4" /> {lesson.previous_lesson.title}
                </Link>
              ) : (
                <div />
              )}
              {lesson.next_lesson && (
                <Link
                  href={`/dashboard/courses/${courseId}/lessons/${lesson.next_lesson.id}`}
                  className="sf-card flex items-center gap-2 px-4 py-3 text-xs font-medium hover:border-[var(--accent)]"
                >
                  {lesson.next_lesson.title} <ArrowRight className="h-4 w-4" />
                </Link>
              )}
            </div>
          </div>

          {/* Right Rail: Notes & Timestamp Notes */}
          <aside className="space-y-6">
            <div className="sf-card p-5">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold">Personal Study Notes</h2>
                <span className="text-[11px] text-[var(--text-secondary)]">
                  {saveState === "saving" ? "Saving..." : saveState === "saved" ? "Saved" : "Autosave on"}
                </span>
              </div>
              <input
                type="text"
                value={noteTitle}
                onChange={(e) => setNoteTitle(e.target.value)}
                className="mt-3 w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-1.5 text-xs font-medium outline-none focus:border-[var(--accent)]"
              />
              <textarea
                rows={7}
                value={noteBody}
                onChange={(e) => setNoteBody(e.target.value)}
                placeholder="Write key insights as you study (autosaves)..."
                className="mt-2 w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] p-3 text-xs leading-relaxed outline-none focus:border-[var(--accent)]"
              />
            </div>

            <div className="sf-card p-5">
              <h2 className="flex items-center gap-1.5 text-sm font-semibold">
                <Pin className="h-3.5 w-3.5 text-[var(--accent)]" /> Timestamped Notes
              </h2>
              <form onSubmit={addTimestampNote} className="mt-3 space-y-2">
                <div className="flex gap-2">
                  <input
                    type="number"
                    min={0}
                    value={tsSecInput}
                    onChange={(e) => setTsSecInput(e.target.value)}
                    placeholder="Sec"
                    className="w-20 rounded-lg border border-[var(--border)] bg-[var(--bg)] px-2.5 py-1.5 font-mono text-xs"
                  />
                  <input
                    type="text"
                    value={tsText}
                    onChange={(e) => setTsText(e.target.value)}
                    placeholder="Note at this timestamp..."
                    className="flex-1 rounded-lg border border-[var(--border)] bg-[var(--bg)] px-2.5 py-1.5 text-xs"
                  />
                </div>
                <button
                  type="submit"
                  className="w-full rounded-lg bg-[var(--accent-soft)] py-1.5 text-xs font-semibold text-[var(--accent)]"
                >
                  Pin Timestamp Note
                </button>
              </form>

              <ul className="mt-3 space-y-2">
                {lesson.timestamp_notes.map((tn) => (
                  <li key={tn.id}>
                    <button
                      type="button"
                      onClick={() => {
                        setVideoStartSec(tn.timestamp_sec);
                        setViewMode("video");
                      }}
                      className="flex w-full items-start gap-2 rounded-lg border border-[var(--border)] bg-[var(--bg)] p-2.5 text-left text-xs hover:border-[var(--accent)]"
                    >
                      <span className="rounded bg-[var(--accent-soft)] px-1.5 py-0.5 font-mono text-[11px] font-medium text-[var(--accent)]">
                        {formatDurationSeconds(tn.timestamp_sec)}
                      </span>
                      <span>{tn.content}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          </aside>
        </div>
      )}

      {/* Quiz View */}
      {activeTab === "quiz" && (
        <div className="sf-card mx-auto max-w-2xl p-6 sm:p-8">
          {!quiz ? (
            <p className="text-sm text-[var(--text-secondary)]">Loading quiz...</p>
          ) : quizResult ? (
            <div className="space-y-5">
              <div className="flex items-center justify-between border-b border-[var(--border)] pb-4">
                <div>
                  <h2 className="text-xl font-bold">Quiz Score: {quizResult.score_percent}%</h2>
                  <p className="text-xs text-[var(--text-secondary)]">
                    {quizResult.correct_count} of {quizResult.total_questions} correct ·{" "}
                    {quizResult.passed ? "Passed" : "Review recommended"}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setQuizResult(null);
                    setQIdx(0);
                  }}
                  className="sf-pill-btn inline-flex items-center gap-1.5 border border-[var(--border)] px-4 py-2 text-xs font-semibold"
                >
                  <RotateCcw className="h-3.5 w-3.5" /> Retake
                </button>
              </div>

              {quizResult.results.map((r) => (
                <div
                  key={r.question_id}
                  className={`rounded-xl border p-4 text-xs ${
                    r.is_correct
                      ? "border-[var(--success-fg)]/40 bg-[var(--success-bg)]/40"
                      : "border-[var(--error-fg)]/40 bg-[var(--error-bg)]/40"
                  }`}
                >
                  <p className="font-semibold text-sm">{r.prompt}</p>
                  <p className="mt-1">Your answer: {r.user_answer || "(blank)"}</p>
                  <p className="mt-0.5 font-medium">Expected: {r.correct_answer}</p>
                  <p className="mt-1.5 text-[var(--text-secondary)]">{r.feedback}</p>
                  {!r.is_correct && r.source_timestamp_sec !== null && (
                    <button
                      type="button"
                      onClick={() => {
                        setVideoStartSec(r.source_timestamp_sec || 0);
                        setViewMode("video");
                        setActiveTab("lesson");
                      }}
                      className="mt-2 inline-flex items-center gap-1 font-mono text-[var(--accent)] underline"
                    >
                      <RotateCcw className="h-3 w-3" /> Replay {formatDurationSeconds(r.source_timestamp_sec)}
                    </button>
                  )}
                </div>
              ))}
            </div>
          ) : currentQuestion ? (
            <div className="space-y-5">
              <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
                <span>
                  Question {qIdx + 1} of {quiz.questions.length}
                </span>
                <span className="uppercase">{currentQuestion.question_type.replace("_", " ")}</span>
              </div>

              <h2 className="text-lg font-semibold">{currentQuestion.prompt}</h2>

              {currentQuestion.options ? (
                <div className="space-y-2">
                  {currentQuestion.options.map((opt) => (
                    <button
                      key={opt}
                      type="button"
                      onClick={() =>
                        setQuizAnswers((prev) => ({ ...prev, [currentQuestion.id]: opt }))
                      }
                      className={`block w-full rounded-xl border px-4 py-3 text-left text-sm ${
                        quizAnswers[currentQuestion.id] === opt
                          ? "border-[var(--accent)] bg-[var(--accent-soft)]/50 font-medium"
                          : "border-[var(--border)] bg-[var(--bg)]"
                      }`}
                    >
                      {opt}
                    </button>
                  ))}
                </div>
              ) : (
                <textarea
                  rows={4}
                  value={quizAnswers[currentQuestion.id] || ""}
                  onChange={(e) =>
                    setQuizAnswers((prev) => ({ ...prev, [currentQuestion.id]: e.target.value }))
                  }
                  placeholder="Write your explanation..."
                  className="w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] p-3.5 text-sm outline-none focus:border-[var(--accent)]"
                />
              )}

              <div className="flex justify-between pt-2">
                <button
                  type="button"
                  disabled={qIdx === 0}
                  onClick={() => setQIdx((i) => i - 1)}
                  className="rounded-full border border-[var(--border)] px-4 py-2 text-xs font-medium disabled:opacity-40"
                >
                  Previous
                </button>
                {qIdx + 1 < quiz.questions.length ? (
                  <button
                    type="button"
                    onClick={() => setQIdx((i) => i + 1)}
                    className="sf-pill-btn bg-[var(--accent)] px-5 py-2 text-xs font-semibold text-white"
                  >
                    Next Question
                  </button>
                ) : (
                  <button
                    type="button"
                    disabled={quizSubmitting}
                    onClick={submitQuiz}
                    className="sf-pill-btn inline-flex items-center gap-1.5 bg-[var(--accent)] px-5 py-2 text-xs font-semibold text-white"
                  >
                    {quizSubmitting && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                    Submit Quiz
                  </button>
                )}
              </div>
            </div>
          ) : null}
        </div>
      )}

      {/* AI Tutor View */}
      {activeTab === "tutor" && (
        <div className="sf-card mx-auto flex h-[540px] max-w-3xl flex-col p-5">
          <div className="border-b border-[var(--border)] pb-3">
            <h2 className="flex items-center gap-2 text-sm font-semibold">
              <Bot className="h-4 w-4 text-[var(--accent)]" /> Course-Aware RAG AI Tutor
            </h2>
            <p className="text-xs text-[var(--text-secondary)]">
              Answers are grounded in your course chunks with verified source citations.
            </p>
          </div>

          <div className="flex-1 space-y-3 overflow-y-auto py-4">
            {tutorMessages.length === 0 && (
              <p className="text-center text-xs text-[var(--text-secondary)] py-10">
                Ask for a simpler explanation, an example, or practice questions on {lesson.title}.
              </p>
            )}
            {tutorMessages.map((m) => (
              <div
                key={m.id}
                className={`rounded-xl p-3.5 text-sm ${
                  m.role === "user"
                    ? "ml-auto max-w-[80%] bg-[var(--accent)] text-white"
                    : "mr-auto max-w-[90%] border border-[var(--border)] bg-[var(--bg)]"
                }`}
              >
                <p className="whitespace-pre-line">
                  {m.role === "assistant" ? renderFormattedText(m.content) : m.content}
                </p>
                {m.citations && m.citations.length > 0 && (
                  <div className="mt-2.5 flex flex-wrap gap-1.5">
                    {m.citations.map((c, idx) => (
                      <span
                        key={idx}
                        className="rounded-full bg-[var(--accent-soft)] px-2.5 py-0.5 text-[11px] font-medium text-[var(--accent)]"
                      >
                        {c.source_label}
                        {c.timestamp_sec !== null ? ` (${formatDurationSeconds(c.timestamp_sec)})` : ""}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>

          <form onSubmit={sendTutorMessage} className="flex gap-2 border-t border-[var(--border)] pt-3">
            <input
              type="text"
              value={tutorPrompt}
              onChange={(e) => setTutorPrompt(e.target.value)}
              placeholder="Ask a question about this lesson..."
              className="flex-1 rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3.5 py-2.5 text-sm outline-none focus:border-[var(--accent)]"
            />
            <button
              type="submit"
              disabled={tutorSending}
              className="sf-pill-btn inline-flex items-center gap-1.5 bg-[var(--accent)] px-4 py-2 text-xs font-semibold text-white disabled:opacity-60"
            >
              {tutorSending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
              Ask
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
