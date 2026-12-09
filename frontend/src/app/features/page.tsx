import Link from "next/link";
import {
  Brain,
  CalendarDays,
  CheckSquare,
  Compass,
  FileText,
  Globe,
  MessageSquare,
  Youtube,
} from "lucide-react";
import { PublicNavbar } from "@/shared/components/PublicNavbar";
import { PublicFooter } from "@/shared/components/PublicFooter";

const FEATURES = [
  {
    icon: Youtube,
    title: "YouTube Video & Playlist Builder",
    desc: "Convert public educational videos and playlists into sequenced modules and lessons with real transcript timestamps.",
  },
  {
    icon: CheckSquare,
    title: "Adaptive Placement Diagnostics",
    desc: "Quickly test what you already understand so mastered lessons are skipped and your learning time drops.",
  },
  {
    icon: FileText,
    title: "AI & Timestamped Study Notes",
    desc: "Structured summary, detailed, definition, and revision notes alongside timestamp-anchored annotations with autosave.",
  },
  {
    icon: Brain,
    title: "Multi-Format Lesson Quizzes",
    desc: "Multiple choice, true/false, short answer, and conceptual questions with deterministic + rubric grading.",
  },
  {
    icon: CalendarDays,
    title: "Personalized Daily Study Planner",
    desc: "Schedule 30, 60, 90, or 120 minutes per day across your preferred days with manual rescheduling.",
  },
  {
    icon: Compass,
    title: "Structured Learning Roadmaps",
    desc: "Follow curated skill trees or build custom multi-course roadmaps with prerequisites and progress tracking.",
  },
  {
    icon: MessageSquare,
    title: "Course-Aware RAG AI Tutor",
    desc: "Ask questions grounded strictly in your course lessons with verified source citations and zero invented references.",
  },
  {
    icon: Globe,
    title: "Community Course Library",
    desc: "Publish courses you choose to share or clone public community courses into your private study workspace.",
  },
];

export default function FeaturesPage() {
  return (
    <div className="min-h-screen bg-[var(--bg)]">
      <PublicNavbar />
      <main className="mx-auto max-w-5xl px-4 py-16">
        <div className="text-center">
          <h1 className="text-4xl font-bold tracking-tight">
            Designed for <span className="italic text-[var(--accent)]">real comprehension</span>
          </h1>
          <p className="mx-auto mt-3 max-w-2xl text-sm text-[var(--text-secondary)] sm:text-base">
            Every workflow in STUDYFORGE AI connects source material directly to active recall,
            spaced repetition, and daily consistency.
          </p>
        </div>

        <div className="mt-12 grid gap-6 sm:grid-cols-2">
          {FEATURES.map((f) => {
            const Icon = f.icon;
            return (
              <div key={f.title} className="sf-card p-6">
                <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-[var(--accent-soft)] text-[var(--accent)]">
                  <Icon className="h-5 w-5" />
                </span>
                <h2 className="mt-4 text-lg font-semibold">{f.title}</h2>
                <p className="mt-2 text-sm leading-relaxed text-[var(--text-secondary)]">{f.desc}</p>
              </div>
            );
          })}
        </div>

        <div className="mt-12 text-center">
          <Link
            href="/register"
            className="sf-pill-btn inline-flex bg-[var(--accent)] px-6 py-3 text-sm font-semibold text-white hover:bg-[var(--accent-hover)]"
          >
            Start Learning Free
          </Link>
        </div>
      </main>
      <PublicFooter />
    </div>
  );
}
