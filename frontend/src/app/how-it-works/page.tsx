import Link from "next/link";
import { PublicNavbar } from "@/shared/components/PublicNavbar";
import { PublicFooter } from "@/shared/components/PublicFooter";

const STEPS = [
  {
    num: "01",
    title: "Choose Your Learning Resource",
    body: "Paste a YouTube video or playlist URL, upload a PDF up to 20 MB, paste study text, or supply a public educational article URL.",
  },
  {
    num: "02",
    title: "Configure Depth & Pace",
    body: "Set difficulty (Beginner, Intermediate, Advanced), target lessons, learning goal, and daily study time (30–120 minutes).",
  },
  {
    num: "03",
    title: "13-Stage Resumable AI Pipeline",
    body: "STUDYFORGE AI validates the source, extracts transcripts/text, structures modules and lessons, writes notes and quizzes, and indexes RAG chunks with pause/retry recovery.",
  },
  {
    num: "04",
    title: "Take the Placement Diagnostic",
    body: "Verify what you already know before starting so mastered lessons are automatically marked skipped.",
  },
  {
    num: "05",
    title: "Learn, Quiz & Revise Daily",
    body: "Follow today's planner tasks, pin timestamped notes, pass quizzes, ask the RAG tutor, and retain concepts via spaced-repetition cards.",
  },
];

export default function HowItWorksPage() {
  return (
    <div className="min-h-screen bg-[var(--bg)]">
      <PublicNavbar />
      <main className="mx-auto max-w-4xl px-4 py-16">
        <div className="text-center">
          <h1 className="text-4xl font-bold tracking-tight">How STUDYFORGE AI Works</h1>
          <p className="mt-3 text-sm text-[var(--text-secondary)] sm:text-base">
            Five clear steps from raw educational content to verified mastery.
          </p>
        </div>

        <div className="mt-12 space-y-4">
          {STEPS.map((s) => (
            <div key={s.num} className="sf-card flex flex-col gap-4 p-6 sm:flex-row sm:items-start">
              <span className="font-mono text-2xl font-bold text-[var(--accent)]">{s.num}</span>
              <div>
                <h2 className="text-lg font-semibold">{s.title}</h2>
                <p className="mt-1.5 text-sm leading-relaxed text-[var(--text-secondary)]">
                  {s.body}
                </p>
              </div>
            </div>
          ))}
        </div>

        <div className="mt-10 text-center">
          <Link
            href="/register"
            className="sf-pill-btn inline-flex bg-[var(--accent)] px-6 py-3 text-sm font-semibold text-white"
          >
            Try It Now
          </Link>
        </div>
      </main>
      <PublicFooter />
    </div>
  );
}
