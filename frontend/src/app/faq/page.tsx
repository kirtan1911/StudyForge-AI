import { PublicNavbar } from "@/shared/components/PublicNavbar";
import { PublicFooter } from "@/shared/components/PublicFooter";

const FAQS = [
  {
    q: "What learning sources does STUDYFORGE AI support?",
    a: "You can convert public YouTube videos, YouTube playlists, PDF documents (up to 20 MB), public educational webpage URLs, and pasted study text into structured courses.",
  },
  {
    q: "How does the placement test save time?",
    a: "Before starting a course, you can answer diagnostic questions mapped to course concepts. Lessons covering concepts you already demonstrate are marked skipped automatically.",
  },
  {
    q: "Does STUDYFORGE AI fabricate video timestamps or citations?",
    a: "Never. Video timestamps are only attached when real transcript segment timings are retrieved from the public source, and the RAG AI tutor only cites retrieved course chunks.",
  },
  {
    q: "Are my uploaded PDFs and private courses visible to others?",
    a: "No. Every generated course is private by default. Only courses you explicitly publish appear in the Community directory, and original uploaded files are never exposed.",
  },
  {
    q: "What happens if course generation pauses or encounters a temporary error?",
    a: "Each of the 13 generation stages checkpoints its progress in the database. You can pause, cancel, or resume from the last completed stage without duplicating lessons.",
  },
];

export default function FAQPage() {
  return (
    <div className="min-h-screen bg-[var(--bg)]">
      <PublicNavbar />
      <main className="mx-auto max-w-3xl px-4 py-16">
        <h1 className="text-center text-4xl font-bold tracking-tight">Frequently Asked Questions</h1>
        <div className="mt-10 space-y-4">
          {FAQS.map((item) => (
            <div key={item.q} className="sf-card p-6">
              <h2 className="text-base font-semibold">{item.q}</h2>
              <p className="mt-2 text-sm leading-relaxed text-[var(--text-secondary)]">{item.a}</p>
            </div>
          ))}
        </div>
      </main>
      <PublicFooter />
    </div>
  );
}
