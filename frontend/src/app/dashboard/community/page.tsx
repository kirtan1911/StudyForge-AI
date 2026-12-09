"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Bookmark, Flag, Globe, Search, Users } from "lucide-react";
import { apiRequest } from "@/shared/lib/api";
import { CardSkeleton } from "@/shared/components/Skeletons";

interface CommunityCourse {
  id: string;
  course_id: string;
  title: string;
  description: string;
  difficulty: string;
  category: string;
  lesson_count: number;
  estimated_total_minutes: number;
  publisher_name: string;
  learner_count: number;
  save_count: number;
  joined_course_id: string | null;
  is_saved: boolean;
}

export default function CommunityPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("All");

  const { data, isLoading } = useQuery({
    queryKey: ["community-courses", search, category],
    queryFn: () => {
      const qs = new URLSearchParams();
      if (search.trim()) qs.set("q", search.trim());
      if (category !== "All") qs.set("category", category);
      return apiRequest<CommunityCourse[]>(`/community/courses?${qs.toString()}`);
    },
  });

  const joinCourse = async (id: string) => {
    try {
      const res = await apiRequest<{ course_id: string }>(`/community/courses/${id}/join`, {
        method: "POST",
      });
      toast.success("Course added to your library!");
      router.push(`/dashboard/courses/${res.course_id}`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Could not join course");
    }
  };

  const toggleSave = async (id: string) => {
    await apiRequest(`/community/courses/${id}/save`, { method: "POST" });
    queryClient.invalidateQueries({ queryKey: ["community-courses"] });
  };

  const reportCourse = async (id: string) => {
    const reason = window.prompt("Reason for reporting this public course:");
    if (!reason || reason.trim().length < 3) return;
    await apiRequest(`/community/courses/${id}/report`, {
      method: "POST",
      body: JSON.stringify({ reason: reason.trim(), details: "" }),
    });
    toast.success("Thank you. Report submitted for review.");
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Community Courses</h1>
        <p className="text-sm text-[var(--text-secondary)]">
          Browse and join structured courses explicitly shared by fellow learners.
        </p>
      </div>

      <div className="flex flex-col gap-3 sm:flex-row">
        <div className="relative flex-1">
          <Search className="absolute left-3.5 top-3 h-4 w-4 text-[var(--text-secondary)]" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search community courses..."
            className="w-full rounded-xl border border-[var(--border)] bg-[var(--surface)] py-2.5 pl-10 pr-4 text-sm outline-none focus:border-[var(--accent)]"
          />
        </div>
        <select
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          aria-label="Filter category"
          className="rounded-xl border border-[var(--border)] bg-[var(--surface)] px-4 py-2.5 text-sm"
        >
          <option value="All">All categories</option>
          <option value="Programming & AI">Programming & AI</option>
          <option value="Python">Python</option>
          <option value="Web Development">Web Development</option>
          <option value="General">General</option>
        </select>
      </div>

      {isLoading ? (
        <CardSkeleton count={3} />
      ) : !data?.length ? (
        <div className="sf-card p-10 text-center">
          <Globe className="mx-auto h-10 w-10 text-[var(--accent)]" />
          <h2 className="mt-3 text-lg font-semibold">No public courses in this filter yet</h2>
          <p className="mt-1 text-xs text-[var(--text-secondary)]">
            Publish one of your own courses from My Courses → Syllabus to share it with learners.
          </p>
        </div>
      ) : (
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {data.map((c) => (
            <div key={c.id} className="sf-card flex flex-col justify-between p-5">
              <div>
                <div className="flex items-center justify-between text-xs">
                  <span className="rounded-full bg-[var(--accent-soft)] px-2.5 py-0.5 font-medium text-[var(--accent)]">
                    {c.category}
                  </span>
                  <div className="flex items-center gap-1">
                    <button
                      type="button"
                      onClick={() => toggleSave(c.id)}
                      aria-label="Save course"
                      className={`p-1 ${c.is_saved ? "text-[var(--accent)]" : "text-[var(--text-secondary)]"}`}
                    >
                      <Bookmark className="h-4 w-4" />
                    </button>
                    <button
                      type="button"
                      onClick={() => reportCourse(c.id)}
                      aria-label="Report course"
                      className="p-1 text-[var(--text-secondary)] hover:text-[var(--error-fg)]"
                    >
                      <Flag className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
                <h2 className="mt-3 text-base font-semibold">{c.title}</h2>
                <p className="mt-1 line-clamp-2 text-xs text-[var(--text-secondary)]">{c.description}</p>
              </div>

              <div className="mt-5">
                <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
                  <span>By {c.publisher_name}</span>
                  <span className="inline-flex items-center gap-1">
                    <Users className="h-3.5 w-3.5" /> {c.learner_count}
                  </span>
                </div>
                {c.joined_course_id ? (
                  <button
                    type="button"
                    onClick={() => router.push(`/dashboard/courses/${c.joined_course_id}`)}
                    className="sf-pill-btn mt-4 w-full border border-[var(--accent)] py-2 text-xs font-semibold text-[var(--accent)]"
                  >
                    Open Enrolled Course
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={() => joinCourse(c.id)}
                    className="sf-pill-btn mt-4 w-full bg-[var(--accent)] py-2 text-xs font-semibold text-white"
                  >
                    Join Course ({c.lesson_count} lessons)
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
