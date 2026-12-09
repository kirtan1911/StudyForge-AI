import { PublicNavbar } from "@/shared/components/PublicNavbar";
import { PublicFooter } from "@/shared/components/PublicFooter";

export default function PrivacyPage() {
  return (
    <div className="min-h-screen bg-[var(--bg)]">
      <PublicNavbar />
      <main className="mx-auto max-w-3xl px-4 py-16">
        <h1 className="text-3xl font-bold">Privacy Policy</h1>
        <div className="sf-card mt-6 space-y-4 p-6 text-sm leading-relaxed text-[var(--text-secondary)]">
          <p>
            We collect only the account information (name, email, learning preferences) and study
            activity required to operate your personalized learning workspace.
          </p>
          <p>
            Passwords are hashed using Argon2id and sessions are stored in secure HttpOnly cookies.
            API keys for AI providers are kept strictly server-side and never exposed in browser
            bundles.
          </p>
          <p>
            You may export your study notes or delete your account at any time from Dashboard →
            Settings.
          </p>
        </div>
      </main>
      <PublicFooter />
    </div>
  );
}
