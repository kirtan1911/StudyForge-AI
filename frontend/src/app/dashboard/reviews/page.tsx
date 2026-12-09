"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { RotateCw } from "lucide-react";
import { apiRequest } from "@/shared/lib/api";

interface ReviewPayload {
  due_count: number;
  total_count: number;
  cards: Array<{
    id: string;
    course_title: string;
    front_prompt: string;
    back_answer: string;
    interval_days: number;
    ease_factor: number;
    is_due: boolean;
  }>;
}

export default function ReviewsPage() {
  const queryClient = useQueryClient();
  const [flipped, setFlipped] = useState(false);

  const { data, isLoading } = useQuery({
    queryKey: ["review-cards"],
    queryFn: () => apiRequest<ReviewPayload>("/reviews?due_only=true"),
  });

  const currentCard = data?.cards[0];

  const rateCard = async (quality: number) => {
    if (!currentCard) return;
    try {
      const res = await apiRequest<{ interval_days: number }>(`/reviews/${currentCard.id}/review`, {
        method: "POST",
        body: JSON.stringify({ quality_rating: quality }),
      });
      toast.success(`Next review scheduled in ${res.interval_days} day(s)`);
      setFlipped(false);
      queryClient.invalidateQueries({ queryKey: ["review-cards"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-overview"] });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to save review");
    }
  };

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Spaced Repetition Reviews</h1>
          <p className="text-sm text-[var(--text-secondary)]">
            Review due concept flashcards scheduled using adaptive intervals.
          </p>
        </div>
        <span className="rounded-full bg-[var(--accent-soft)] px-3 py-1 text-xs font-semibold text-[var(--accent)]">
          {data?.due_count ?? 0} due
        </span>
      </div>

      {isLoading ? (
        <div className="sf-card h-64 animate-pulse" />
      ) : !currentCard ? (
        <div className="sf-card p-10 text-center">
          <RotateCw className="mx-auto h-10 w-10 text-[var(--accent)]" />
          <h2 className="mt-3 text-lg font-semibold">All caught up!</h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            No flashcards are due right now. New cards are added automatically when you generate a course.
          </p>
        </div>
      ) : (
        <div className="sf-card p-8 text-center">
          <p className="text-xs font-medium text-[var(--text-secondary)]">{currentCard.course_title}</p>
          <h2 className="mt-4 text-xl font-semibold">{currentCard.front_prompt}</h2>

          {flipped ? (
            <div className="mt-6 space-y-6">
              <div className="rounded-xl border border-[var(--border)] bg-[var(--bg)] p-5 text-sm leading-relaxed">
                {currentCard.back_answer}
              </div>
              <div className="grid grid-cols-4 gap-2">
                {[
                  { label: "Again", q: 1 },
                  { label: "Hard", q: 3 },
                  { label: "Good", q: 4 },
                  { label: "Easy", q: 5 },
                ].map((btn) => (
                  <button
                    key={btn.label}
                    type="button"
                    onClick={() => rateCard(btn.q)}
                    className="rounded-xl border border-[var(--border)] bg-[var(--bg)] py-2.5 text-xs font-semibold hover:border-[var(--accent)]"
                  >
                    {btn.label}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <button
              type="button"
              onClick={() => setFlipped(true)}
              className="sf-pill-btn mt-8 bg-[var(--accent)] px-6 py-2.5 text-sm font-semibold text-white"
            >
              Show Answer
            </button>
          )}
        </div>
      )}
    </div>
  );
}
