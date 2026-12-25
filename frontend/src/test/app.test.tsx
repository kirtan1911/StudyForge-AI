import React from "react";
import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { ThemeToggle } from "@/shared/components/ThemeToggle";
import { InteractiveShowcases } from "@/features/marketing/InteractiveShowcases";
import { ErrorBoundary } from "@/shared/components/ErrorBoundary";
import { AppProviders } from "@/shared/providers/AppProviders";
import StudyClipsPage from "@/app/dashboard/clips/page";

vi.mock("next/navigation", () => ({
  usePathname: () => "/",
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
}));

describe("STUDYFORGE AI UI Components", () => {
  it("toggles light and dark theme class on documentElement", () => {
    global.fetch = vi.fn().mockResolvedValue({
      ok: true,
      text: async () => JSON.stringify({ success: true, data: { authenticated: false, user: null } }),
    }) as unknown as typeof fetch;

    render(
      <AppProviders>
        <ThemeToggle />
      </AppProviders>
    );
    const btn = screen.getByRole("button", { name: /toggle light and dark theme/i });
    fireEvent.click(btn);
    expect(document.documentElement.classList.contains("dark")).toBe(true);
    fireEvent.click(btn);
    expect(document.documentElement.classList.contains("dark")).toBe(false);
  });

  it("updates interactive showcase pace and video/article toggle", () => {
    render(<InteractiveShowcases />);
    expect(screen.getByText(/Everything you need to/i)).toBeInTheDocument();

    const paceBtn = screen.getByRole("button", { name: "30 min/day" });
    fireEvent.click(paceBtn);
    expect(screen.getByText(/at 30 min\/day/i)).toBeInTheDocument();

    const articleBtn = screen.getByRole("button", { name: /Article/i });
    fireEvent.click(articleBtn);
    expect(screen.getByText(/Structured Study Notes:/i)).toBeInTheDocument();
  });

  it("catches component errors cleanly inside ErrorBoundary", () => {
    const Broken = () => {
      throw new Error("Simulated render crash");
    };
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    render(
      <ErrorBoundary>
        <Broken />
      </ErrorBoundary>
    );
    expect(screen.getByText(/We hit an unexpected snag/i)).toBeInTheDocument();
    expect(screen.getByText(/Simulated render crash/i)).toBeInTheDocument();
    spy.mockRestore();
  });

  it("renders Study Clips Studio with segmentation presets and YouTube compliance notice", async () => {
    global.fetch = vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/auth/session")) {
        return {
          ok: true,
          text: async () =>
            JSON.stringify({
              success: true,
              data: { authenticated: true, user: { id: "u1", email: "a@b.com", full_name: "Test" } },
            }),
        };
      }
      if (url.includes("/clips/projects")) {
        return {
          ok: true,
          text: async () => JSON.stringify({ success: true, data: [] }),
        };
      }
      return {
        ok: true,
        text: async () => JSON.stringify({ success: true, data: null }),
      };
    }) as unknown as typeof fetch;

    render(
      <AppProviders>
        <StudyClipsPage />
      </AppProviders>
    );

    expect(screen.getByText(/Study Clips Studio/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "20m" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /AI Topic Chapters/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Upload Licensed Video/i })).toBeInTheDocument();
    expect(screen.getByText(/Direct MP4 extraction from YouTube is disabled/i)).toBeInTheDocument();
  });
});
