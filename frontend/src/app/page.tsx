import Link from "next/link";
import { ArrowRight, CheckCircle2, PlayCircle, Sparkles } from "lucide-react";
import { PublicNavbar } from "@/shared/components/PublicNavbar";
import { PublicFooter } from "@/shared/components/PublicFooter";
import { InteractiveShowcases } from "@/features/marketing/InteractiveShowcases";

const SAMPLE_MODULES = [
  {
    day: "Day 1",
    title: "Foundations & Core Mental Models",
    duration: "45 min",
    lessons: [
      "What makes an AI workflow structured vs. ad-hoc",
      "Chunking long lectures into atomic concepts",
    ],
  },
  {
    day: "Day 2",
    title: "Applied Practice & Assessment",
    duration: "50 min",
    lessons: [
      "Worked examples and timestamped takeaways",
      "Lesson quiz with rubric feedback",
    ],
  },
];

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-[var(--bg)]">
      <PublicNavbar />

      <main>
        {/* Hero */}
        <section className="mx-auto max-w-5xl px-4 pb-16 pt-16 text-center sm:pt-24">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border)] bg-[var(--surface)] px-4 py-1.5 text-xs font-medium text-[var(--text-secondary)]">
            <Sparkles className="h-3.5 w-3.5 text-[var(--accent)]" />
            AI-Powered Personalized Learning Platform
          </span>

          <h1 className="mx-auto mt-6 max-w-3xl text-4xl font-bold tracking-tight sm:text-6xl sm:leading-[1.08]">
            Turn Any Learning Resource Into Your{" "}
            <span className="italic text-[var(--accent)]">Personal AI Course.</span>
          </h1>

          <p className="mx-auto mt-5 max-w-2xl text-base leading-relaxed text-[var(--text-secondary)] sm:text-lg">
            Paste a YouTube video or playlist, upload a PDF, or drop in an article. Get structured
            lessons, placement tests, timestamped notes, quizzes, and a daily study plan you actually
            finish.
          </p>

          <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
            <Link
              href="/register"
              className="sf-pill-btn inline-flex items-center gap-2 bg-[var(--accent)] px-6 py-3 text-sm font-semibold text-white hover:bg-[var(--accent-hover)]"
            >
              Start Learning <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              href="/login?next=/dashboard/create"
              className="sf-pill-btn inline-flex items-center gap-2 border border-[var(--border)] bg-[var(--surface)] px-6 py-3 text-sm font-semibold hover:bg-[var(--surface-muted)]"
            >
              <PlayCircle className="h-4 w-4 text-[var(--accent)]" /> Paste a YouTube Link
            </Link>
          </div>
        </section>

        {/* How it works 3-step summary */}
        <section id="how-it-works" className="mx-auto max-w-5xl px-4 py-12">
          <div className="text-center">
            <h2 className="text-2xl font-bold tracking-tight sm:text-3xl">
              From a 6-hour video to a plan you finish
            </h2>
          </div>
          <div className="mt-8 grid gap-6 md:grid-cols-3">
            {[
              {
                step: "1",
                title: "Paste a link or upload a PDF",
                desc: "Drop in a YouTube video, playlist, public article, or PDF. STUDYFORGE AI validates the source and extracts structured sections.",
              },
              {
                step: "2",
                title: "Skip what you already know",
                desc: "Take a quick placement diagnostic and choose 30–120 minutes/day so your schedule focuses strictly on new concepts.",
              },
              {
                step: "3",
                title: "Learn, quiz, revise, finish",
                desc: "Study distraction-free notes, test understanding with rubric-graded quizzes, and ask the course-aware RAG AI tutor anytime.",
              },
            ].map((item) => (
              <div key={item.step} className="sf-card p-6">
                <span className="font-mono text-3xl font-bold text-[var(--accent)]">{item.step}</span>
                <h3 className="mt-3 text-lg font-semibold">{item.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-[var(--text-secondary)]">
                  {item.desc}
                </p>
              </div>
            ))}
          </div>
        </section>

        {/* Interactive Feature Showcases */}
        <InteractiveShowcases />

        {/* Sample Course Preview */}
        <section className="mx-auto max-w-5xl px-4 py-12">
          <div className="sf-card p-6 sm:p-10">
            <div className="flex flex-col justify-between gap-4 border-b border-[var(--border)] pb-6 sm:flex-row sm:items-center">
              <div>
                <span className="rounded-full bg-[var(--accent-soft)] px-3 py-1 text-xs font-medium text-[var(--accent)]">
                  Sample Course Preview
                </span>
                <h2 className="mt-3 text-2xl font-bold">
                  Applied Python & Async Systems (Structured Syllabus)
                </h2>
                <p className="mt-1 text-sm text-[var(--text-secondary)]">
                  Example output structure generated from an educational playlist or document.
                </p>
              </div>
              <Link
                href="/register"
                className="sf-pill-btn shrink-0 bg-[var(--accent)] px-5 py-2.5 text-sm font-medium text-white hover:bg-[var(--accent-hover)]"
              >
                Build your own
              </Link>
            </div>

            <div className="mt-6 grid gap-4 md:grid-cols-2">
              {SAMPLE_MODULES.map((m) => (
                <div key={m.day} className="rounded-xl border border-[var(--border)] bg-[var(--bg)] p-5">
                  <div className="flex items-center justify-between text-xs font-medium text-[var(--text-secondary)]">
                    <span className="rounded-full bg-[var(--surface)] px-2.5 py-0.5 border border-[var(--border)]">
                      {m.day}
                    </span>
                    <span className="font-mono">{m.duration}</span>
                  </div>
                  <h3 className="mt-3 font-semibold">{m.title}</h3>
                  <ul className="mt-3 space-y-2 text-sm text-[var(--text-secondary)]">
                    {m.lessons.map((l) => (
                      <li key={l} className="flex items-start gap-2">
                        <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[var(--accent)]" />
                        <span>{l}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Illustrative Learner Examples (Explicitly labeled as illustrative) */}
        <section className="mx-auto max-w-5xl px-4 py-12">
          <div className="text-center">
            <span className="rounded-full border border-[var(--border)] bg-[var(--surface)] px-3 py-1 text-xs font-medium text-[var(--text-secondary)]">
              Illustrative Learning Scenarios
            </span>
            <h2 className="mt-3 text-2xl font-bold sm:text-3xl">
              Designed for learners who finish what they start
            </h2>
          </div>
          <div className="mt-8 grid gap-6 md:grid-cols-3">
            {[
              {
                initials: "AR",
                role: "Illustrative Scenario · CS Student",
                quote:
                  "Splitting a 7-hour database lecture series into 45-minute daily blocks with end-of-lesson quizzes kept me consistent through finals.",
              },
              {
                initials: "MK",
                role: "Illustrative Scenario · Backend Engineer",
                quote:
                  "The placement test skipped syntax basics I already knew so I could focus directly on async patterns and concurrency.",
              },
              {
                initials: "PS",
                role: "Illustrative Scenario · Career Switcher",
                quote:
                  "Pinning timestamped notes and reviewing due concept cards every morning made technical interviews much less stressful.",
              },
            ].map((item) => (
              <div key={item.initials} className="sf-card p-6">
                <p className="text-sm leading-relaxed text-[var(--text-secondary)]">
                  &ldquo;{item.quote}&rdquo;
                </p>
                <div className="mt-5 flex items-center gap-3">
                  <span className="flex h-9 w-9 items-center justify-center rounded-full bg-[var(--accent-soft)] text-xs font-semibold text-[var(--accent)]">
                    {item.initials}
                  </span>
                  <span className="text-xs font-medium text-[var(--text-secondary)]">
                    {item.role}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </section>

        {/* CTA Banner */}
        <section className="mx-auto max-w-5xl px-4 py-8">
          <div className="sf-card flex flex-col items-center justify-between gap-6 bg-[var(--accent-soft)]/50 p-8 text-center sm:flex-row sm:text-left">
            <div>
              <h2 className="text-2xl font-bold">Ready to build your first AI course?</h2>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">
                Create a free account and turn any video, PDF, or article into a structured plan.
              </p>
            </div>
            <Link
              href="/register"
              className="sf-pill-btn shrink-0 bg-[var(--accent)] px-6 py-3 text-sm font-semibold text-white hover:bg-[var(--accent-hover)]"
            >
              Start Learning Free
            </Link>
          </div>
        </section>
      </main>

      <PublicFooter />
    </div>
  );
}
