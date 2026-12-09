import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import "./globals.css";
import { AppProviders } from "@/shared/providers/AppProviders";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: {
    default: "STUDYFORGE AI — Turn Any Learning Resource Into Your Personal AI Course",
    template: "%s | STUDYFORGE AI",
  },
  description:
    "Convert educational YouTube videos, playlists, PDFs, and articles into structured AI courses with placement tests, study notes, quizzes, daily plans, and a RAG tutor.",
  openGraph: {
    title: "STUDYFORGE AI",
    description: "Turn Any Learning Resource Into Your Personal AI Course.",
    type: "website",
  },
  twitter: {
    card: "summary_large_image",
    title: "STUDYFORGE AI",
    description: "Turn Any Learning Resource Into Your Personal AI Course.",
  },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning className={`${inter.variable} ${jetbrainsMono.variable}`}>
      <body className="min-h-screen bg-[var(--bg)] text-[var(--text-primary)]">
        <AppProviders>{children}</AppProviders>
      </body>
    </html>
  );
}
