"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import {
  CheckCircle2,
  ClipboardPaste,
  FileText,
  Globe,
  Loader2,
  Pause,
  Play,
  RotateCcw,
  Sparkles,
  Upload,
  XCircle,
  Youtube,
} from "lucide-react";
import { apiRequest } from "@/shared/lib/api";

type SourceMode = "youtube" | "pdf" | "text" | "webpage";

interface InspectedSource {
  source_type: "youtube_video" | "youtube_playlist" | "pdf" | "webpage";
  canonical_url?: string;
  title: string;
  author_or_channel?: string;
  thumbnail_url?: string | null;
  transcript_available?: boolean;
  transcript_notice?: string;
  raw_text?: string;
  preview_text?: string;
}

interface JobStatus {
  id: string;
  course_id: string | null;
  status: string;
  current_step: number;
  current_step_label: string;
  progress_percent: number;
  error_message: string | null;
}

export default function CreateCoursePage() {
  const router = useRouter();
  const [mode, setMode] = useState<SourceMode>("youtube");
  const [urlInput, setUrlInput] = useState("");
  const [inspecting, setInspecting] = useState(false);
  const [inspected, setInspected] = useState<InspectedSource | null>(null);

  // Course config
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [rawText, setRawText] = useState("");
  const [difficulty, setDifficulty] = useState<"beginner" | "intermediate" | "advanced">("beginner");
  const [language, setLanguage] = useState("English");
  const [learningGoal, setLearningGoal] = useState("");
  const [dailyMinutes, setDailyMinutes] = useState<30 | 60 | 90 | 120>(60);
  const [style, setStyle] = useState<"balanced" | "visual" | "practical" | "deep_dive">("balanced");
  const [numLessons, setNumLessons] = useState(4);
  const [quizDifficulty, setQuizDifficulty] = useState<"beginner" | "intermediate" | "advanced">("intermediate");

  const [job, setJob] = useState<JobStatus | null>(null);
  const [submitting, setSubmitting] = useState(false);

  // Poll active generation job
  useEffect(() => {
    if (!job || ["completed", "failed", "canceled", "paused"].includes(job.status)) return;
    const timer = setInterval(async () => {
      try {
        const fresh = await apiRequest<JobStatus>(`/courses/jobs/${job.id}`);
        setJob(fresh);
        if (fresh.status === "completed" && fresh.course_id) {
          toast.success("Your AI course is ready!");
          clearInterval(timer);
        } else if (fresh.status === "failed") {
          toast.error(fresh.error_message || "Generation failed");
          clearInterval(timer);
        }
      } catch {
        // keep polling transiently
      }
    }, 1000);
    return () => clearInterval(timer);
  }, [job]);

  const handlePaste = async () => {
    try {
      const clip = await navigator.clipboard.readText();
      if (clip) setUrlInput(clip.trim());
    } catch {
      toast.info("Clipboard permission unavailable — paste with Ctrl+V.");
    }
  };

  const handleInspectUrl = async () => {
    if (!urlInput.trim()) {
      toast.error("Please enter a URL first.");
      return;
    }
    setInspecting(true);
    try {
      const res = await apiRequest<InspectedSource>("/courses/inspect-url", {
        method: "POST",
        body: JSON.stringify({
          source_type: mode === "youtube" ? "youtube" : "webpage",
          url: urlInput.trim(),
        }),
      });
      setInspected(res);
      if (!title) setTitle(res.title);
      toast.success("Source verified and metadata loaded");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Could not inspect URL");
    } finally {
      setInspecting(false);
    }
  };

  const handlePdfUpload = async (file: File) => {
    setInspecting(true);
    try {
      const form = new FormData();
      form.append("file", file);
      const res = await apiRequest<InspectedSource>("/courses/inspect-pdf", {
        method: "POST",
        body: form,
        isFormData: true,
      });
      setInspected(res);
      setTitle(res.title);
      setRawText(res.raw_text || "");
      toast.success("PDF text extracted securely");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "PDF extraction failed");
    } finally {
      setInspecting(false);
    }
  };

  const startGeneration = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) {
      toast.error("Please enter a course title.");
      return;
    }
    setSubmitting(true);
    try {
      const sourceType =
        mode === "youtube"
          ? inspected?.source_type === "youtube_playlist"
            ? "youtube_playlist"
            : "youtube_video"
          : mode;

      const created = await apiRequest<JobStatus>("/courses/generate", {
        method: "POST",
        headers: {
          "Idempotency-Key": `gen-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
        },
        body: JSON.stringify({
          source_type: sourceType,
          source_url: mode === "youtube" || mode === "webpage" ? (inspected?.canonical_url || urlInput.trim()) : null,
          raw_text: rawText.trim() || null,
          author_or_channel: inspected?.author_or_channel || null,
          title: title.trim(),
          description: description.trim(),
          difficulty,
          language,
          learning_goal: learningGoal.trim(),
          daily_study_minutes: dailyMinutes,
          preferred_style: style,
          num_lessons: numLessons,
          quiz_difficulty: quizDifficulty,
        }),
      });
      setJob(created);
      toast.success("13-stage AI course generation started");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to start generation");
    } finally {
      setSubmitting(false);
    }
  };

  const controlJob = async (action: "pause" | "resume" | "cancel") => {
    if (!job) return;
    try {
      const updated = await apiRequest<JobStatus>(`/courses/jobs/${job.id}/${action}`, {
        method: "POST",
      });
      setJob(updated);
      toast.info(`Job ${action}d`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : `Failed to ${action}`);
    }
  };

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Create AI Course</h1>
        <p className="text-sm text-[var(--text-secondary)]">
          Convert any public YouTube video, playlist, PDF, webpage, or text notes into a structured course.
        </p>
      </div>

      {/* Source Tabs */}
      <div className="flex flex-wrap gap-2">
        {[
          { id: "youtube" as const, label: "YouTube Video / Playlist", icon: Youtube },
          { id: "pdf" as const, label: "PDF Document", icon: Upload },
          { id: "text" as const, label: "Educational Text", icon: FileText },
          { id: "webpage" as const, label: "Public Webpage", icon: Globe },
        ].map((tab) => {
          const Icon = tab.icon;
          const active = mode === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => {
                setMode(tab.id);
                setInspected(null);
              }}
              className={`inline-flex items-center gap-2 rounded-full px-4 py-2 text-xs font-semibold transition-colors ${
                active
                  ? "bg-[var(--accent)] text-white"
                  : "border border-[var(--border)] bg-[var(--surface)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              <Icon className="h-3.5 w-3.5" /> {tab.label}
            </button>
          );
        })}
      </div>

      {/* Real-time Generation Progress Card */}
      {job && (
        <div className="sf-card border-[var(--accent)] p-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <span className="text-xs font-semibold uppercase tracking-wider text-[var(--accent)]">
                Stage {job.current_step} of 13 · {job.status}
              </span>
              <h2 className="mt-1 text-base font-semibold">{job.current_step_label}</h2>
            </div>
            <span className="font-mono text-lg font-bold text-[var(--accent)]">
              {job.progress_percent}%
            </span>
          </div>

          <div className="mt-3 h-2.5 overflow-hidden rounded-full bg-[var(--surface-muted)]">
            <div
              className="h-full rounded-full bg-[var(--accent)] transition-all duration-300"
              style={{ width: `${job.progress_percent}%` }}
            />
          </div>

          {job.error_message && (
            <p className="mt-3 rounded-lg bg-[var(--error-bg)] p-3 text-xs text-[var(--error-fg)]">
              {job.error_message}
            </p>
          )}

          <div className="mt-4 flex flex-wrap gap-2">
            {["queued", "running"].includes(job.status) && (
              <>
                <button
                  type="button"
                  onClick={() => controlJob("pause")}
                  className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border)] px-3.5 py-1.5 text-xs font-medium"
                >
                  <Pause className="h-3.5 w-3.5" /> Pause
                </button>
                <button
                  type="button"
                  onClick={() => controlJob("cancel")}
                  className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border)] px-3.5 py-1.5 text-xs font-medium text-[var(--error-fg)]"
                >
                  <XCircle className="h-3.5 w-3.5" /> Cancel
                </button>
              </>
            )}
            {["paused", "failed"].includes(job.status) && (
              <button
                type="button"
                onClick={() => controlJob("resume")}
                className="inline-flex items-center gap-1.5 rounded-full bg-[var(--accent)] px-4 py-1.5 text-xs font-semibold text-white"
              >
                {job.status === "failed" ? (
                  <>
                    <RotateCcw className="h-3.5 w-3.5" /> Retry from checkpoint
                  </>
                ) : (
                  <>
                    <Play className="h-3.5 w-3.5" /> Resume
                  </>
                )}
              </button>
            )}
            {job.status === "completed" && job.course_id && (
              <button
                type="button"
                onClick={() => router.push(`/dashboard/courses/${job.course_id}`)}
                className="inline-flex items-center gap-1.5 rounded-full bg-[var(--success-fg)] px-5 py-2 text-xs font-semibold text-white"
              >
                <CheckCircle2 className="h-4 w-4" /> Open Generated Course
              </button>
            )}
          </div>
        </div>
      )}

      {/* Source Input & Config Form */}
      <form onSubmit={startGeneration} className="sf-card space-y-6 p-6">
        {(mode === "youtube" || mode === "webpage") && (
          <div>
            <label className="block text-xs font-medium text-[var(--text-secondary)]">
              {mode === "youtube" ? "YouTube Video or Playlist URL" : "Public Educational Webpage URL"}
            </label>
            <div className="mt-1.5 flex flex-col gap-2 sm:flex-row">
              <input
                type="url"
                value={urlInput}
                onChange={(e) => setUrlInput(e.target.value)}
                placeholder={
                  mode === "youtube"
                    ? "https://www.youtube.com/watch?v=..."
                    : "https://docs.python.org/3/tutorial/..."
                }
                className="flex-1 rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3.5 py-2.5 font-mono text-sm outline-none focus:border-[var(--accent)]"
              />
              <button
                type="button"
                onClick={handlePaste}
                className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-[var(--border)] px-3.5 py-2.5 text-xs font-medium hover:bg-[var(--surface-muted)]"
              >
                <ClipboardPaste className="h-4 w-4" /> Paste
              </button>
              <button
                type="button"
                onClick={handleInspectUrl}
                disabled={inspecting}
                className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-[var(--text-primary)] px-4 py-2.5 text-xs font-semibold text-[var(--bg)] disabled:opacity-60"
              >
                {inspecting && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                Inspect Source
              </button>
            </div>
          </div>
        )}

        {mode === "pdf" && (
          <div>
            <label className="block text-xs font-medium text-[var(--text-secondary)]">
              Upload PDF Document (max 20 MB)
            </label>
            <input
              type="file"
              accept=".pdf,application/pdf"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) handlePdfUpload(file);
              }}
              className="mt-2 block w-full rounded-xl border border-dashed border-[var(--border)] bg-[var(--bg)] p-4 text-sm"
            />
          </div>
        )}

        {inspected && (
          <div className="rounded-xl border border-[var(--border)] bg-[var(--bg)] p-4 text-xs">
            <div className="flex items-center justify-between">
              <span className="font-semibold text-[var(--accent)]">
                Source Detected: {inspected.source_type.replace("_", " ")}
              </span>
              {inspected.author_or_channel && (
                <span className="text-[var(--text-secondary)]">{inspected.author_or_channel}</span>
              )}
            </div>
            <p className="mt-1 font-medium text-sm">{inspected.title}</p>
            {inspected.transcript_notice && (
              <p className="mt-1 text-[var(--text-secondary)]">{inspected.transcript_notice}</p>
            )}
          </div>
        )}

        {(mode === "text" || (mode === "youtube" && inspected && !inspected.transcript_available)) && (
          <div>
            <label className="block text-xs font-medium text-[var(--text-secondary)]">
              {mode === "text"
                ? "Paste Educational Content / Lecture Notes"
                : "Optional Transcript or Topic Notes (if captions are unavailable)"}
            </label>
            <textarea
              rows={5}
              value={rawText}
              onChange={(e) => setRawText(e.target.value)}
              placeholder="Paste study material, lecture transcript, or key concepts (min 40 chars for text courses)..."
              className="mt-1.5 w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] p-3.5 text-sm outline-none focus:border-[var(--accent)]"
            />
          </div>
        )}

        <div className="grid gap-4 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <label className="block text-xs font-medium text-[var(--text-secondary)]">Course Title</label>
            <input
              type="text"
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g., Mastering Python Asyncio"
              className="mt-1 w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3.5 py-2.5 text-sm outline-none focus:border-[var(--accent)]"
            />
          </div>

          <div className="sm:col-span-2">
            <label className="block text-xs font-medium text-[var(--text-secondary)]">Description</label>
            <input
              type="text"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="What will you master in this course?"
              className="mt-1 w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3.5 py-2.5 text-sm outline-none focus:border-[var(--accent)]"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-[var(--text-secondary)]">Difficulty</label>
            <select
              value={difficulty}
              onChange={(e) => setDifficulty(e.target.value as typeof difficulty)}
              className="mt-1 w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3.5 py-2.5 text-sm"
            >
              <option value="beginner">Beginner</option>
              <option value="intermediate">Intermediate</option>
              <option value="advanced">Advanced</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-[var(--text-secondary)]">Learning Language</label>
            <input
              type="text"
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3.5 py-2.5 text-sm"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-[var(--text-secondary)]">Learning Goal</label>
            <input
              type="text"
              value={learningGoal}
              onChange={(e) => setLearningGoal(e.target.value)}
              placeholder="Build production projects / Exam prep"
              className="mt-1 w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3.5 py-2.5 text-sm"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-[var(--text-secondary)]">Daily Study Duration</label>
            <select
              value={dailyMinutes}
              onChange={(e) => setDailyMinutes(Number(e.target.value) as 30 | 60 | 90 | 120)}
              className="mt-1 w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3.5 py-2.5 text-sm"
            >
              <option value={30}>30 minutes</option>
              <option value={60}>60 minutes</option>
              <option value={90}>90 minutes</option>
              <option value={120}>120 minutes</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-[var(--text-secondary)]">Preferred Learning Style</label>
            <select
              value={style}
              onChange={(e) => setStyle(e.target.value as typeof style)}
              className="mt-1 w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3.5 py-2.5 text-sm"
            >
              <option value="balanced">Balanced</option>
              <option value="visual">Visual & Examples</option>
              <option value="practical">Hands-On Practical</option>
              <option value="deep_dive">Conceptual Deep Dive</option>
            </select>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-[var(--text-secondary)]">Lessons</label>
              <input
                type="number"
                min={2}
                max={12}
                value={numLessons}
                onChange={(e) => setNumLessons(Number(e.target.value))}
                className="mt-1 w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3 py-2.5 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-[var(--text-secondary)]">Quiz Level</label>
              <select
                value={quizDifficulty}
                onChange={(e) => setQuizDifficulty(e.target.value as typeof quizDifficulty)}
                className="mt-1 w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3 py-2.5 text-sm"
              >
                <option value="beginner">Beginner</option>
                <option value="intermediate">Intermediate</option>
                <option value="advanced">Advanced</option>
              </select>
            </div>
          </div>
        </div>

        <button
          type="submit"
          disabled={submitting}
          className="sf-pill-btn flex w-full items-center justify-center gap-2 bg-[var(--accent)] py-3 text-sm font-semibold text-white hover:bg-[var(--accent-hover)] disabled:opacity-60"
        >
          {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
          Generate Personalized AI Course
        </button>
      </form>
    </div>
  );
}
