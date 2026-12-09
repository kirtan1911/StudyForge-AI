"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { BookOpen, PlusCircle, Search, Trash2 } from "lucide-react";
import { apiRequest } from "@/shared/lib/api";
import { CardSkeleton } from "@/shared/components/Skeletons";

interface CourseItem {
  id: string;
  title: string;
  description: string;
  difficulty: string;
  category: string;
  estimated_total_minutes: number;
  total_lessons: number;
  completed_lessons: number;
  progress_percent: number;
  source_type: string;
  visibility: string;
  status: string;
}

export default function CoursesPage() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [debouncedQ, setDebouncedQ] = useState("");
  const [difficulty, setDifficulty] = useState("");
  const [page, setPage] = useState(1);

  useEffect(() => {
    const t = setTimeout(() => {
      setDebouncedQ(search);
      setPage(1);
    }, 350);
    return () => clearTimeout(t);
  }, [search]);

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["my-courses", debouncedQ, difficulty, page],
    queryFn: () => {
      const qs = new URLSearchParams({ page: String(page), limit: "9" });
      if (debouncedQ) qs.set("q", debouncedQ);
      if (difficulty) qs.set("difficulty", difficulty);
      return apiRequest<{ items: CourseItem[]; total: number }>(`/courses?${qs.toString()}`);
    },
  });

  const handleDelete = async (id: string, title: string) => {
    if (!window.confirm(`Delete "${title}"? This removes it from your active library.`)) return;
    try {
      await apiRequest(`/courses/${id}`, { method: "DELETE" });
      toast.success("Course deleted");
      queryClient.invalidateQueries({ queryKey: ["my-courses"] });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Delete failed");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">My Courses</h1>
          <p className="text-sm text-[var(--text-secondary)]">
            All courses you generated or joined from the community.
          </p>
        </div>
        <Link
          href="/dashboard/create"
          className="sf-pill-btn inline-flex items-center gap-2 bg-[var(--accent)] px-4 py-2 text-sm font-semibold text-white"
        >
          <PlusCircle className="h-4 w-4" /> Create Course
        </Link>
      </div>

      {/* Filters */}
      <div className="flex flex-col gap-3 sm:flex-row">
        <div className="relative flex-1">
          <Search className="absolute left-3.5 top-3 h-4 w-4 text-[var(--text-secondary)]" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search courses..."
            className="w-full rounded-xl border border-[var(--border)] bg-[var(--surface)] py-2.5 pl-10 pr-4 text-sm outline-none focus:border-[var(--accent)]"
          />
        </div>
        <select
          value={difficulty}
          onChange={(e) => {
            setDifficulty(e.target.value);
            setPage(1);
          }}
          aria-label="Filter by difficulty"
          className="rounded-xl border border-[var(--border)] bg-[var(--surface)] px-4 py-2.5 text-sm outline-none focus:border-[var(--accent)]"
        >
          <option value="">All levels</option>
          <option value="beginner">Beginner</option>
          <option value="intermediate">Intermediate</option>
          <option value="advanced">Advanced</option>
        </select>
      </div>

      {isLoading ? (
        <CardSkeleton count={6} />
      ) : isError ? (
        <div className="sf-card p-8 text-center">
          <p className="text-sm text-[var(--error-fg)]">Failed to load courses.</p>
          <button
            type="button"
            onClick={() => refetch()}
            className="sf-pill-btn mt-4 bg-[var(--accent)] px-4 py-2 text-xs font-semibold text-white"
          >
            Retry
          </button>
        </div>
      ) : !data?.items.length ? (
        <div className="sf-card p-10 text-center">
          <BookOpen className="mx-auto h-10 w-10 text-[var(--accent)]" />
          <h2 className="mt-3 text-lg font-semibold">No courses yet</h2>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Paste a YouTube video, upload a PDF, or paste study text to generate your first course.
          </p>
          <Link
            href="/dashboard/create"
            className="sf-pill-btn mt-5 inline-flex bg-[var(--accent)] px-5 py-2.5 text-sm font-semibold text-white"
          >
            Create your first course
          </Link>
        </div>
      ) : (
        <>
          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {data.items.map((c) => (
              <div key={c.id} className="sf-card flex flex-col justify-between p-5">
                <div>
                  <div className="flex items-center justify-between text-xs">
                    <span className="rounded-full bg-[var(--accent-soft)] px-2.5 py-0.5 font-medium capitalize text-[var(--accent)]">
                      {c.difficulty}
                    </span>
                    <button
                      type="button"
                      onClick={() => handleDelete(c.id, c.title)}
                      aria-label={`Delete ${c.title}`}
                      className="rounded-lg p-1 text-[var(--text-secondary)] hover:bg-[var(--error-bg)] hover:text-[var(--error-fg)]"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                  <Link href={`/dashboard/courses/${c.id}`} className="mt-3 block">
                    <h3 className="text-base font-semibold hover:text-[var(--accent)]">{c.title}</h3>
                  </Link>
                  <p className="mt-1 line-clamp-2 text-xs text-[var(--text-secondary)]">
                    {c.description || "Structured AI course"}
                  </p>
                </div>

                <div className="mt-5">
                  <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
                    <span>
                      {c.completed_lessons}/{c.total_lessons} lessons
                    </span>
                    <span className="font-mono">{c.progress_percent}%</span>
                  </div>
                  <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-[var(--surface-muted)]">
                    <div
                      className="h-full rounded-full bg-[var(--accent)]"
                      style={{ width: `${c.progress_percent}%` }}
                    />
                  </div>
                  <Link
                    href={`/dashboard/courses/${c.id}`}
                    className="sf-pill-btn mt-4 block border border-[var(--border)] py-2 text-center text-xs font-semibold hover:bg-[var(--surface-muted)]"
                  >
                    Open Syllabus
                  </Link>
                </div>
              </div>
            ))}
          </div>

          {data.total > 9 && (
            <div className="flex justify-center gap-2">
              <button
                type="button"
                disabled={page === 1}
                onClick={() => setPage((p) => p - 1)}
                className="rounded-lg border border-[var(--border)] px-3 py-1.5 text-xs disabled:opacity-40"
              >
                Previous
              </button>
              <span className="px-3 py-1.5 text-xs text-[var(--text-secondary)]">Page {page}</span>
              <button
                type="button"
                disabled={page * 9 >= data.total}
                onClick={() => setPage((p) => p + 1)}
                className="rounded-lg border border-[var(--border)] px-3 py-1.5 text-xs disabled:opacity-40"
              >
                Next
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
