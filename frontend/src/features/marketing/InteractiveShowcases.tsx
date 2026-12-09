"use client";

import { useState } from "react";
import { motion } from "framer-motion";
import {
  CheckCircle2,
  Clock,
  FileText,
  GitBranch,
  Play,
  RotateCcw,
  Sparkles,
  Video,
} from "lucide-react";

const SAMPLE_TOPICS = [
  { name: "Python syntax & variables", known: true },
  { name: "Functions & scope", known: true },
  { name: "Asyncio event loops", known: false },
  { name: "Structured concurrency & tasks", known: false },
];

export function InteractiveShowcases() {
  const [knownMap, setKnownMap] = useState<Record<string, boolean>>({
    "Python syntax & variables": true,
    "Functions & scope": true,
    "Asyncio event loops": false,
    "Structured concurrency & tasks": false,
  });
  const [viewMode, setViewMode] = useState<"video" | "article">("video");
  const [dailyMins, setDailyMins] = useState<30 | 60 | 90 | 120>(90);
  const [quizChoice, setQuizChoice] = useState<number | null>(1);
  const [activeTimestamp, setActiveTimestamp] = useState("0:42");

  const knownCount = Object.values(knownMap).filter(Boolean).length;
  const reducedMinutes = Math.max(80, 360 - knownCount * 70);
  const daysNeeded = Math.max(1, Math.ceil(reducedMinutes / dailyMins));

  return (
    <section id="features" className="mx-auto max-w-5xl px-4 py-16">
      <div className="text-center">
        <span className="inline-flex items-center gap-1.5 rounded-full bg-[var(--accent-soft)] px-3.5 py-1 text-xs font-medium text-[var(--accent)]">
          <Sparkles className="h-3.5 w-3.5" /> Features
        </span>
        <h2 className="mt-4 text-3xl font-bold tracking-tight sm:text-4xl">
          Everything you need to{" "}
          <span className="italic text-[var(--accent)]">finish that 6-hour playlist.</span>
        </h2>
      </div>

      <div className="mt-12 space-y-6">
        {/* 1. Placement Test Reduction */}
        <motion.div
          initial={{ opacity: 0, y: 12 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true }}
          className="sf-card p-6 sm:p-8"
        >
          <div className="grid gap-6 md:grid-cols-2 md:items-center">
            <div className="space-y-3 rounded-xl border border-[var(--border)] bg-[var(--bg)] p-4">
              <div className="flex items-center justify-between text-xs font-medium text-[var(--text-secondary)]">
                <span>Original: 6h 00m</span>
                <span className="rounded-full bg-[var(--accent-soft)] px-2.5 py-0.5 text-[var(--accent)]">
                  Personalized: {Math.floor(reducedMinutes / 60)}h {reducedMinutes % 60}m
                </span>
              </div>
              {SAMPLE_TOPICS.map((t) => {
                const isKnown = knownMap[t.name];
                return (
                  <button
                    key={t.name}
                    type="button"
                    onClick={() =>
                      setKnownMap((prev) => ({ ...prev, [t.name]: !prev[t.name] }))
                    }
                    className="flex w-full items-center justify-between rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3.5 py-2.5 text-left text-sm transition-colors hover:border-[var(--accent)]"
                  >
                    <span>{t.name}</span>
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                        isKnown
                          ? "bg-[var(--success-bg)] text-[var(--success-fg)]"
                          : "bg-[var(--accent-soft)] text-[var(--accent)]"
                      }`}
                    >
                      {isKnown ? "Skipped (Known)" : "To learn"}
                    </span>
                  </button>
                );
              })}
            </div>
            <div>
              <h3 className="text-xl font-semibold">Placement test skips what you know</h3>
              <p className="mt-2 text-sm leading-relaxed text-[var(--text-secondary)]">
                Take a 2-minute diagnostic before starting. Toggle any topic on the left to see how
                STUDYFORGE AI trims mastered lessons from your personal syllabus.
              </p>
            </div>
          </div>
        </motion.div>

        {/* 2. Video / Article Toggle + Timestamp Notes */}
        <div className="grid gap-6 md:grid-cols-2">
          <div className="sf-card p-6">
            <div className="flex items-center justify-between">
              <div className="inline-flex rounded-full border border-[var(--border)] bg-[var(--bg)] p-1">
                <button
                  type="button"
                  onClick={() => setViewMode("video")}
                  className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1 text-xs font-medium transition-colors ${
                    viewMode === "video"
                      ? "bg-[var(--accent)] text-white"
                      : "text-[var(--text-secondary)]"
                  }`}
                >
                  <Video className="h-3.5 w-3.5" /> Video
                </button>
                <button
                  type="button"
                  onClick={() => setViewMode("article")}
                  className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1 text-xs font-medium transition-colors ${
                    viewMode === "article"
                      ? "bg-[var(--accent)] text-white"
                      : "text-[var(--text-secondary)]"
                  }`}
                >
                  <FileText className="h-3.5 w-3.5" /> Article
                </button>
              </div>
              <span className="font-mono text-xs text-[var(--text-secondary)]">Lesson 3 · 14m</span>
            </div>
            <div className="mt-4 rounded-xl border border-[var(--border)] bg-[var(--bg)] p-4 text-sm">
              {viewMode === "video" ? (
                <div className="flex items-center justify-between py-4">
                  <div className="flex items-center gap-3">
                    <span className="flex h-10 w-10 items-center justify-center rounded-full bg-[var(--accent)] text-white">
                      <Play className="h-4 w-4" />
                    </span>
                    <div>
                      <p className="font-medium">Distraction-free player</p>
                      <p className="text-xs text-[var(--text-secondary)]">
                        Jumps straight to lesson segment 14:20
                      </p>
                    </div>
                  </div>
                </div>
              ) : (
                <p className="leading-relaxed text-[var(--text-secondary)]">
                  <strong className="text-[var(--text-primary)]">Structured Study Notes:</strong>{" "}
                  Event loops schedule non-blocking tasks cooperatively, avoiding thread lock overhead
                  for I/O-heavy workloads.
                </p>
              )}
            </div>
            <h3 className="mt-5 text-lg font-semibold">Watch it, then read it</h3>
            <p className="mt-1.5 text-sm text-[var(--text-secondary)]">
              Switch seamlessly between the source video and AI-structured explanations, examples, and
              key takeaways.
            </p>
          </div>

          {/* 3. Timestamped Notes */}
          <div className="sf-card p-6">
            <div className="space-y-2.5 rounded-xl border border-[var(--border)] bg-[var(--bg)] p-4">
              {[
                { time: "0:42", note: "Attention looks back, never ahead." },
                { time: "2:08", note: "MLP layers hold most factual weights." },
                { time: "5:01", note: "Temperature controls sampling diversity." },
              ].map((item) => (
                <button
                  key={item.time}
                  type="button"
                  onClick={() => setActiveTimestamp(item.time)}
                  className={`flex w-full items-center gap-3 rounded-lg border px-3 py-2 text-left text-sm transition-colors ${
                    activeTimestamp === item.time
                      ? "border-[var(--accent)] bg-[var(--accent-soft)]/50"
                      : "border-[var(--border)] bg-[var(--surface)]"
                  }`}
                >
                  <span className="rounded bg-[var(--accent-soft)] px-2 py-0.5 font-mono text-xs font-medium text-[var(--accent)]">
                    {item.time}
                  </span>
                  <span className="truncate">{item.note}</span>
                </button>
              ))}
            </div>
            <h3 className="mt-5 text-lg font-semibold">Notes pinned to the moment</h3>
            <p className="mt-1.5 text-sm text-[var(--text-secondary)]">
              Capture notes anchored to real transcript timestamps. Click any chip to jump back to
              that exact explanation.
            </p>
          </div>
        </div>

        {/* 4. Quiz Moment Replay & Daily Pace */}
        <div className="grid gap-6 md:grid-cols-2">
          <div className="sf-card p-6">
            <div className="rounded-xl border border-[var(--border)] bg-[var(--bg)] p-4">
              <p className="text-sm font-medium">
                Why does the same prompt sometimes yield different completions?
              </p>
              <div className="mt-3 space-y-2">
                {[
                  "Probabilistic token sampling",
                  "The model re-trains on every click",
                ].map((opt, idx) => (
                  <button
                    key={opt}
                    type="button"
                    onClick={() => setQuizChoice(idx)}
                    className={`flex w-full items-center justify-between rounded-lg border px-3 py-2 text-left text-xs ${
                      quizChoice === idx
                        ? idx === 0
                          ? "border-[var(--success-fg)] bg-[var(--success-bg)] text-[var(--success-fg)]"
                          : "border-[var(--error-fg)] bg-[var(--error-bg)] text-[var(--error-fg)]"
                        : "border-[var(--border)] bg-[var(--surface)]"
                    }`}
                  >
                    <span>{opt}</span>
                    {quizChoice === idx && idx === 1 && (
                      <span className="inline-flex items-center gap-1 font-mono">
                        <RotateCcw className="h-3 w-3" /> Replay 5:01
                      </span>
                    )}
                    {quizChoice === idx && idx === 0 && <CheckCircle2 className="h-3.5 w-3.5" />}
                  </button>
                ))}
              </div>
            </div>
            <h3 className="mt-5 text-lg font-semibold">Miss one, replay the moment</h3>
            <p className="mt-1.5 text-sm text-[var(--text-secondary)]">
              Every lesson ends with deterministic + rubric-graded quizzes linked to explanations and
              source timestamps.
            </p>
          </div>

          <div className="sf-card p-6">
            <div className="rounded-xl border border-[var(--border)] bg-[var(--bg)] p-4">
              <div className="flex flex-wrap gap-2">
                {([30, 60, 90, 120] as const).map((m) => (
                  <button
                    key={m}
                    type="button"
                    onClick={() => setDailyMins(m)}
                    className={`rounded-full px-3.5 py-1.5 text-xs font-medium transition-colors ${
                      dailyMins === m
                        ? "bg-[var(--accent)] text-white"
                        : "border border-[var(--border)] bg-[var(--surface)] text-[var(--text-secondary)]"
                    }`}
                  >
                    {m} min/day
                  </button>
                ))}
              </div>
              <div className="mt-4 flex items-center gap-2 text-sm">
                <Clock className="h-4 w-4 text-[var(--accent)]" />
                <span>
                  Estimated pace: <strong>{daysNeeded} study days</strong> at {dailyMins} min/day
                </span>
              </div>
            </div>
            <h3 className="mt-5 text-lg font-semibold">Your pace, every course</h3>
            <p className="mt-1.5 text-sm text-[var(--text-secondary)]">
              Choose 30 to 120 minutes daily. STUDYFORGE AI distributes lessons, quizzes, and reviews
              into a realistic weekly schedule.
            </p>
          </div>
        </div>

        {/* 5. Roadmaps Chain */}
        <div className="sf-card p-6">
          <div className="flex flex-wrap items-center gap-2">
            {["1. Python Basics", "2. Data Structures", "3. SQL & Databases", "4. Machine Learning", "5. Generative AI"].map(
              (stage, i) => (
                <div key={stage} className="flex items-center gap-2">
                  <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border)] bg-[var(--bg)] px-3.5 py-1.5 text-xs font-medium">
                    <GitBranch className="h-3.5 w-3.5 text-[var(--accent)]" />
                    {stage}
                  </span>
                  {i < 4 && <span className="text-[var(--text-secondary)]">→</span>}
                </div>
              )
            )}
          </div>
          <h3 className="mt-4 text-lg font-semibold">Multi-course learning roadmaps</h3>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Chain multiple YouTube courses and documents into sequenced career paths with
            prerequisites and completion tracking.
          </p>
        </div>
      </div>
    </section>
  );
}
