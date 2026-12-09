import React from "react";
import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { ThemeToggle } from "@/shared/components/ThemeToggle";
import { InteractiveShowcases } from "@/features/marketing/InteractiveShowcases";
import { ErrorBoundary } from "@/shared/components/ErrorBoundary";
import { AppProviders } from "@/shared/providers/AppProviders";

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
});
