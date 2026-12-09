"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { CheckCircle2, Compass, Plus } from "lucide-react";
import { apiRequest } from "@/shared/lib/api";

interface RoadmapItem {
  id: string;
  title: string;
  description: string;
  is_curated: boolean;
  estimated_hours: number;
  completed_stages: number;
  total_stages: number;
  progress_percent: number;
  next_recommended_stage: string | null;
  stages: Array<{
    id: string;
    order_index: number;
    stage_title: string;
    objectives: string;
    estimated_hours: number;
    is_completed: boolean;
  }>;
}

export default function RoadmapsPage() {
  const queryClient = useQueryClient();
  const [creating, setCreating] = useState(false);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [stagesText, setStagesText] = useState("Python Basics\nData Structures\nSQL & Databases\nMachine Learning");

  const { data: roadmaps, isLoading } = useQuery({
    queryKey: ["roadmaps"],
    queryFn: () => apiRequest<RoadmapItem[]>("/roadmaps"),
  });

  const toggleStage = async (stageId: string, current: boolean) => {
    try {
      await apiRequest(`/roadmaps/stages/${stageId}`, {
        method: "PATCH",
        body: JSON.stringify({ is_completed: !current }),
      });
      queryClient.invalidateQueries({ queryKey: ["roadmaps"] });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Could not update stage");
    }
  };

  const createRoadmap = async (e: React.FormEvent) => {
    e.preventDefault();
    const lines = stagesText
      .split("\n")
      .map((l) => l.trim())
      .filter(Boolean);
    if (!title.trim() || lines.length === 0) {
      toast.error("Provide a title and at least one stage.");
      return;
    }
    try {
      await apiRequest("/roadmaps", {
        method: "POST",
        body: JSON.stringify({
          title: title.trim(),
          description: description.trim(),
          stages: lines.map((s) => ({
            stage_title: s,
            objectives: `Complete core lessons and quizzes for ${s}`,
            estimated_hours: 6,
          })),
        }),
      });
      toast.success("Custom roadmap saved");
      setCreating(false);
      setTitle("");
      setDescription("");
      queryClient.invalidateQueries({ queryKey: ["roadmaps"] });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to create roadmap");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Learning Roadmaps</h1>
          <p className="text-sm text-[var(--text-secondary)]">
            Chain multiple topics and courses into structured skill tracks.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setCreating((v) => !v)}
          className="sf-pill-btn inline-flex items-center gap-1.5 bg-[var(--accent)] px-4 py-2 text-xs font-semibold text-white"
        >
          <Plus className="h-4 w-4" /> Custom Roadmap
        </button>
      </div>

      {creating && (
        <form onSubmit={createRoadmap} className="sf-card space-y-4 p-6">
          <h2 className="text-base font-semibold">Build Custom Roadmap</h2>
          <input
            type="text"
            required
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Roadmap title (e.g., Cloud & DevOps Track)"
            className="w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3.5 py-2.5 text-sm"
          />
          <input
            type="text"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Short description"
            className="w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3.5 py-2.5 text-sm"
          />
          <div>
            <label className="block text-xs text-[var(--text-secondary)]">
              Stages (one per line)
            </label>
            <textarea
              rows={4}
              value={stagesText}
              onChange={(e) => setStagesText(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] p-3 text-sm"
            />
          </div>
          <button type="submit" className="sf-pill-btn bg-[var(--accent)] px-5 py-2 text-xs font-semibold text-white">
            Save Roadmap
          </button>
        </form>
      )}

      {isLoading ? (
        <div className="sf-card h-48 animate-pulse" />
      ) : (
        <div className="space-y-6">
          {roadmaps?.map((rm) => (
            <section key={rm.id} className="sf-card p-6">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <Compass className="h-4 w-4 text-[var(--accent)]" />
                    <span className="text-xs font-medium text-[var(--accent)]">
                      {rm.is_curated ? "Curated Path" : "Custom Path"} · {rm.estimated_hours}h est.
                    </span>
                  </div>
                  <h2 className="mt-1 text-lg font-bold">{rm.title}</h2>
                  <p className="text-xs text-[var(--text-secondary)]">{rm.description}</p>
                </div>
                <div className="text-right">
                  <span className="font-mono text-sm font-bold text-[var(--accent)]">
                    {rm.progress_percent}%
                  </span>
                  {rm.next_recommended_stage && (
                    <p className="text-xs text-[var(--text-secondary)]">
                      Next: {rm.next_recommended_stage}
                    </p>
                  )}
                </div>
              </div>

              <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                {rm.stages.map((st) => (
                  <button
                    key={st.id}
                    type="button"
                    onClick={() => toggleStage(st.id, st.is_completed)}
                    className={`rounded-xl border p-4 text-left transition-colors ${
                      st.is_completed
                        ? "border-[var(--success-fg)]/40 bg-[var(--success-bg)]/40"
                        : "border-[var(--border)] bg-[var(--bg)] hover:border-[var(--accent)]"
                    }`}
                  >
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-mono text-[var(--text-secondary)]">Stage {st.order_index}</span>
                      <CheckCircle2
                        className={`h-4 w-4 ${
                          st.is_completed ? "text-[var(--success-fg)]" : "text-[var(--text-secondary)]"
                        }`}
                      />
                    </div>
                    <p className="mt-2 text-sm font-semibold">{st.stage_title}</p>
                    <p className="mt-1 line-clamp-2 text-xs text-[var(--text-secondary)]">{st.objectives}</p>
                  </button>
                ))}
              </div>
            </section>
          ))}
        </div>
      )}
    </div>
  );
}
