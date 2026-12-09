import { PublicNavbar } from "@/shared/components/PublicNavbar";
import { PublicFooter } from "@/shared/components/PublicFooter";

export default function TermsPage() {
  return (
    <div className="min-h-screen bg-[var(--bg)]">
      <PublicNavbar />
      <main className="mx-auto max-w-3xl px-4 py-16">
        <h1 className="text-3xl font-bold">Terms and Conditions</h1>
        <div className="sf-card mt-6 space-y-4 p-6 text-sm leading-relaxed text-[var(--text-secondary)]">
          <p>
            By using STUDYFORGE AI, you agree to submit only public educational links or materials
            you are authorized to study. You must not attempt to bypass paywalls, private video
            access controls, or platform rate limits.
          </p>
          <p>
            Courses you create remain private to your account unless you explicitly publish them to
            the Community library. You retain responsibility for content you choose to share publicly.
          </p>
          <p>
            STUDYFORGE AI provides AI-assisted study notes, quizzes, and tutor explanations for
            educational purposes. Always verify critical academic or production decisions against
            primary documentation.
          </p>
        </div>
      </main>
      <PublicFooter />
    </div>
  );
}
