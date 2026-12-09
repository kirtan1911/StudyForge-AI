import Link from "next/link";
import { BookOpenCheck } from "lucide-react";

export function PublicFooter() {
  return (
    <footer className="mt-24 border-t border-[var(--border)] bg-[var(--surface)]">
      <div className="mx-auto max-w-6xl px-6 py-14">
        <div className="grid gap-10 md:grid-cols-4">
          <div className="md:col-span-2">
            <Link href="/" className="inline-flex items-center gap-2 font-semibold">
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-[var(--accent)] text-white">
                <BookOpenCheck className="h-4 w-4" />
              </span>
              <span>
                STUDYFORGE <span className="text-[var(--accent)]">AI</span>
              </span>
            </Link>
            <p className="mt-3 max-w-sm text-sm leading-relaxed text-[var(--text-secondary)]">
              Turn any learning resource into your personal AI course. Convert long YouTube videos,
              playlists, PDFs, and articles into structured lessons, notes, quizzes, and study plans.
            </p>
            <Link
              href="/register"
              className="sf-pill-btn mt-5 inline-flex items-center bg-[var(--text-primary)] px-5 py-2.5 text-sm font-medium text-[var(--bg)]"
            >
              Build your first course →
            </Link>
          </div>

          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
              Product
            </h3>
            <ul className="mt-3 space-y-2.5 text-sm">
              <li><Link href="/features" className="hover:text-[var(--accent)]">Features</Link></li>
              <li><Link href="/how-it-works" className="hover:text-[var(--accent)]">How it works</Link></li>
              <li><Link href="/pricing" className="hover:text-[var(--accent)]">Pricing</Link></li>
              <li><Link href="/faq" className="hover:text-[var(--accent)]">FAQ</Link></li>
            </ul>
          </div>

          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
              Legal & Account
            </h3>
            <ul className="mt-3 space-y-2.5 text-sm">
              <li><Link href="/login" className="hover:text-[var(--accent)]">Sign in</Link></li>
              <li><Link href="/register" className="hover:text-[var(--accent)]">Create account</Link></li>
              <li><Link href="/terms" className="hover:text-[var(--accent)]">Terms & Conditions</Link></li>
              <li><Link href="/privacy" className="hover:text-[var(--accent)]">Privacy Policy</Link></li>
            </ul>
          </div>
        </div>

        <div className="mt-10 flex flex-col items-start justify-between gap-4 border-t border-[var(--border)] pt-6 text-xs text-[var(--text-secondary)] sm:flex-row sm:items-center">
          <p>© {new Date().getFullYear()} STUDYFORGE AI. Built for focused, distraction-free learning.</p>
          <p>Respects creator attribution and public content access policies.</p>
        </div>
      </div>
    </footer>
  );
}
