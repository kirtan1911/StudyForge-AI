"use client";

import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  AlertTriangle,
  CheckCircle2,
  CheckSquare,
  ChevronLeft,
  ChevronRight,
  Clock,
  Download,
  ExternalLink,
  Film,
  Pause,
  Play,
  RefreshCw,
  Scissors,
  ShieldCheck,
  Sparkles,
  Square,
  Trash2,
  Upload,
  Youtube,
} from "lucide-react";
import { API_BASE, apiRequest, formatDurationSeconds } from "@/shared/lib/api";
import { CardSkeleton } from "@/shared/components/Skeletons";

interface ClipSegment {
  id: string;
  order_index: number;
  title: string;
  topic_summary: string;
  start_sec: number;
  end_sec: number;
  duration_sec: number;
  start_label: string;
  end_label: string;
  duration_label: string;
  segmentation_mode: string;
  key_concepts: string[];
}

interface ClipExportJob {
  id: string;
  project_id: string;
  segment_id: string | null;
  title: string;
  start_sec: number;
  end_sec: number;
  duration_sec: number;
  start_label: string;
  end_label: string;
  status: "queued" | "processing" | "completed" | "failed" | "expired";
  progress_percent: number;
  output_file_name: string | null;
  output_file_size_bytes: number | null;
  error_message: string | null;
  expires_at: string | null;
  created_at: string;
}

interface ClipProjectSummary {
  id: string;
  course_id: string | null;
  title: string;
  source_type: "youtube_video" | "uploaded_video";
  source_url: string | null;
  external_video_id: string | null;
  thumbnail_url: string | null;
  author_or_channel: string | null;
  source_file_name: string | null;
  source_file_size_bytes: number | null;
  total_duration_seconds: number;
  total_duration_label: string;
  segmentation_mode: "fixed" | "ai_topic";
  segment_duration_minutes: number;
  download_authorized: boolean;
  export_blocked_reason: string | null;
  segment_count: number;
  created_at: string;
}

interface ClipProjectDetail extends ClipProjectSummary {
  segments: ClipSegment[];
  exports: ClipExportJob[];
}

const PRESET_MINUTES = [5, 10, 15, 20, 30] as const;

function formatBytes(bytes: number | null | undefined): string {
  if (!bytes || bytes <= 0) return "0 KB";
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function StudyClipsContent() {
  const searchParams = useSearchParams();
  const linkedCourseId = searchParams.get("courseId");
  const queryClient = useQueryClient();

  const [sourceTab, setSourceTab] = useState<"youtube" | "upload">("youtube");
  const [ytUrl, setYtUrl] = useState("");
  const [ytDurationMin, setYtDurationMin] = useState("");
  const [uploadTitle, setUploadTitle] = useState("");
  const [uploadFile, setUploadFile] = useState<File | null>(null);

  const [createMode, setCreateMode] = useState<"fixed" | "ai_topic">("fixed");
  const [presetMinutes, setPresetMinutes] = useState<number | "custom">(20);
  const [customMinutes, setCustomMinutes] = useState("25");
  const [creating, setCreating] = useState(false);

  const [activeProjectId, setActiveProjectId] = useState<string | null>(null);
  const [editMode, setEditMode] = useState<"fixed" | "ai_topic">("fixed");
  const [editPresetMin, setEditPresetMin] = useState<number | "custom">(20);
  const [editCustomMin, setEditCustomMin] = useState("25");
  const [resegmenting, setResegmenting] = useState(false);

  const [selectedSegmentIds, setSelectedSegmentIds] = useState<string[]>([]);
  const [activeSegmentId, setActiveSegmentId] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [videoPlaying, setVideoPlaying] = useState(false);
  const [videoCurrentSec, setVideoCurrentSec] = useState(0);
  const [videoActualDur, setVideoActualDur] = useState<number | null>(null);

  const resolvedCreateMinutes =
    presetMinutes === "custom" ? Math.max(1, Math.min(240, Number(customMinutes) || 10)) : presetMinutes;
  const resolvedEditMinutes =
    editPresetMin === "custom" ? Math.max(1, Math.min(240, Number(editCustomMin) || 10)) : editPresetMin;

  const { data: projects, isLoading: listLoading } = useQuery({
    queryKey: ["clip-projects"],
    queryFn: () => apiRequest<ClipProjectSummary[]>("/clips/projects"),
  });

  // Auto-open or create project when coming from a course via ?courseId=...
  useEffect(() => {
    if (!linkedCourseId) return;
    let cancelled = false;
    (async () => {
      try {
        const res = await apiRequest<ClipProjectDetail>(`/clips/projects/from-course/${linkedCourseId}`, {
          method: "POST",
        });
        if (!cancelled) {
          setActiveProjectId(res.id);
          queryClient.invalidateQueries({ queryKey: ["clip-projects"] });
        }
      } catch (err) {
        if (!cancelled) {
          toast.error(err instanceof Error ? err.message : "Could not load clips for this course");
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [linkedCourseId, queryClient]);

  useEffect(() => {
    if (!activeProjectId && projects && projects.length > 0 && !linkedCourseId) {
      setActiveProjectId(projects[0].id);
    }
  }, [projects, activeProjectId, linkedCourseId]);

  const {
    data: project,
    isLoading: projectLoading,
    refetch: refetchProject,
  } = useQuery({
    queryKey: ["clip-project", activeProjectId],
    queryFn: () => apiRequest<ClipProjectDetail>(`/clips/projects/${activeProjectId}`),
    enabled: Boolean(activeProjectId),
    refetchInterval: (query) => {
      const data = query.state.data as ClipProjectDetail | undefined;
      const hasPending = data?.exports?.some(
        (j) => j.status === "queued" || j.status === "processing"
      );
      return hasPending ? 1500 : false;
    },
  });

  useEffect(() => {
    if (!project) return;
    setEditMode(project.segmentation_mode);
    if ((PRESET_MINUTES as readonly number[]).includes(project.segment_duration_minutes)) {
      setEditPresetMin(project.segment_duration_minutes);
    } else {
      setEditPresetMin("custom");
      setEditCustomMin(String(project.segment_duration_minutes));
    }
    setSelectedSegmentIds([]);
    if (project.segments.length > 0) {
      setActiveSegmentId((prev) =>
        project.segments.some((s) => s.id === prev) ? prev : project.segments[0].id
      );
    } else {
      setActiveSegmentId(null);
    }
  }, [project?.id, project?.segments.length]);

  const activeSegment = useMemo(
    () => project?.segments.find((s) => s.id === activeSegmentId) || project?.segments[0] || null,
    [project, activeSegmentId]
  );

  // Seek HTML5 player cleanly when activeSegment changes
  const seekToSegment = (seg: ClipSegment, autoPlay = true) => {
    setActiveSegmentId(seg.id);
    if (project?.source_type === "uploaded_video" && videoRef.current) {
      videoRef.current.currentTime = seg.start_sec;
      setVideoCurrentSec(seg.start_sec);
      if (autoPlay) {
        videoRef.current.play().catch(() => {});
      }
    }
  };

  const handleVideoTimeUpdate = () => {
    const el = videoRef.current;
    if (!el || !activeSegment) return;
    const cur = Math.floor(el.currentTime);
    setVideoCurrentSec(cur);
    if (el.currentTime >= activeSegment.end_sec && !el.paused) {
      el.pause();
    }
  };

  const handleCreateYouTube = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ytUrl.trim()) {
      toast.error("Please paste a valid YouTube video URL.");
      return;
    }
    setCreating(true);
    try {
      const durMin = Number(ytDurationMin);
      const created = await apiRequest<ClipProjectDetail>("/clips/projects/from-youtube", {
        method: "POST",
        body: JSON.stringify({
          url: ytUrl.trim(),
          segmentation_mode: createMode,
          segment_duration_minutes: resolvedCreateMinutes,
          duration_seconds_override: durMin > 0 ? Math.round(durMin * 60) : undefined,
        }),
      });
      toast.success(`Analyzed video and created ${created.segments.length} study segment(s).`);
      setActiveProjectId(created.id);
      setYtUrl("");
      setYtDurationMin("");
      queryClient.invalidateQueries({ queryKey: ["clip-projects"] });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Could not analyze YouTube URL");
    } finally {
      setCreating(false);
    }
  };

  const handleUploadVideo = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!uploadFile) {
      toast.error("Please select a video file (.mp4, .mov, .webm, .mkv).");
      return;
    }
    setCreating(true);
    try {
      const form = new FormData();
      form.append("file", uploadFile);
      if (uploadTitle.trim()) form.append("title", uploadTitle.trim());
      form.append("segmentation_mode", createMode);
      form.append("segment_duration_minutes", String(resolvedCreateMinutes));
      const created = await apiRequest<ClipProjectDetail>("/clips/projects/upload", {
        method: "POST",
        body: form,
        isFormData: true,
      });
      toast.success(`Uploaded video (${created.total_duration_label}) and ready for FFmpeg clipping.`);
      setActiveProjectId(created.id);
      setUploadFile(null);
      setUploadTitle("");
      queryClient.invalidateQueries({ queryKey: ["clip-projects"] });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Video upload failed");
    } finally {
      setCreating(false);
    }
  };

  const handleRegenerateSegments = async () => {
    if (!project) return;
    setResegmenting(true);
    try {
      const updated = await apiRequest<ClipProjectDetail>(`/clips/projects/${project.id}/segment`, {
        method: "POST",
        body: JSON.stringify({
          segmentation_mode: editMode,
          segment_duration_minutes: resolvedEditMinutes,
        }),
      });
      queryClient.setQueryData(["clip-project", project.id], updated);
      toast.success(`Generated ${updated.segments.length} study segment(s).`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Segmentation failed");
    } finally {
      setResegmenting(false);
    }
  };

  const handleExportSegments = async (ids: string[]) => {
    if (!project || ids.length === 0) return;
    if (!project.download_authorized) {
      toast.error(
        project.export_blocked_reason ||
          "Direct MP4 export is disabled for YouTube URLs. Use timestamp preview or upload an authorized file."
      );
      return;
    }
    setExporting(true);
    try {
      await apiRequest<ClipExportJob[]>("/clips/exports", {
        method: "POST",
        body: JSON.stringify({
          project_id: project.id,
          segment_ids: ids,
        }),
      });
      toast.success(`Started MP4 export for ${ids.length} segment(s).`);
      refetchProject();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to start clip export");
    } finally {
      setExporting(false);
    }
  };

  const handleDeleteProject = async (id: string) => {
    try {
      await apiRequest(`/clips/projects/${id}`, { method: "DELETE" });
      toast.success("Clip project and temporary files removed.");
      if (activeProjectId === id) setActiveProjectId(null);
      queryClient.invalidateQueries({ queryKey: ["clip-projects"] });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Delete failed");
    }
  };

  const handleDeleteExport = async (exportId: string) => {
    try {
      await apiRequest(`/clips/exports/${exportId}`, { method: "DELETE" });
      toast.success("Exported clip cleaned up.");
      refetchProject();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Could not clean up export");
    }
  };

  const handleCleanupExpired = async () => {
    try {
      const res = await apiRequest<{ cleaned_count: number }>("/clips/exports/cleanup", {
        method: "POST",
      });
      toast.success(`Cleaned up ${res.cleaned_count} expired file(s).`);
      refetchProject();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Cleanup failed");
    }
  };

  const toggleSelectSegment = (id: string) => {
    setSelectedSegmentIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const activeSegmentIndex = project?.segments.findIndex((s) => s.id === activeSegment?.id) ?? -1;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-[var(--accent-soft)] px-3 py-1 text-xs font-medium text-[var(--accent)]">
            <Scissors className="h-3.5 w-3.5" /> Study Video Clipping & Export
          </span>
          <h1 className="mt-2 text-2xl font-bold tracking-tight sm:text-3xl">
            Study Clips Studio
          </h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Divide long lectures into 5–30 minute or AI topic chapters, preview exact timestamps, and export offline MP4 study clips from authorized video files.
          </p>
        </div>
      </div>

      {/* Create New Clip Project */}
      <section className="sf-card p-6">
        <div className="flex flex-wrap items-center gap-2 border-b border-[var(--border)] pb-4">
          <button
            type="button"
            onClick={() => setSourceTab("youtube")}
            className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-semibold transition-colors ${
              sourceTab === "youtube"
                ? "bg-[var(--accent)] text-white"
                : "bg-[var(--surface-muted)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            }`}
          >
            <Youtube className="h-4 w-4" /> Analyze YouTube Video
          </button>
          <button
            type="button"
            onClick={() => setSourceTab("upload")}
            className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-semibold transition-colors ${
              sourceTab === "upload"
                ? "bg-[var(--accent)] text-white"
                : "bg-[var(--surface-muted)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            }`}
          >
            <Upload className="h-4 w-4" /> Upload Licensed Video (MP4 Export)
          </button>
        </div>

        {/* Shared Segmentation Options */}
        <div className="mt-5 grid gap-4 md:grid-cols-2">
          <div>
            <label className="text-xs font-semibold text-[var(--text-secondary)]">
              Segmentation Strategy
            </label>
            <div className="mt-2 grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => setCreateMode("fixed")}
                className={`flex items-center justify-center gap-1.5 rounded-xl border px-3 py-2.5 text-xs font-medium ${
                  createMode === "fixed"
                    ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)]"
                    : "border-[var(--border)] bg-[var(--bg)] text-[var(--text-secondary)]"
                }`}
              >
                <Clock className="h-3.5 w-3.5" /> Fixed Intervals
              </button>
              <button
                type="button"
                onClick={() => setCreateMode("ai_topic")}
                className={`flex items-center justify-center gap-1.5 rounded-xl border px-3 py-2.5 text-xs font-medium ${
                  createMode === "ai_topic"
                    ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)]"
                    : "border-[var(--border)] bg-[var(--bg)] text-[var(--text-secondary)]"
                }`}
              >
                <Sparkles className="h-3.5 w-3.5" /> AI Topic Chapters
              </button>
            </div>
          </div>

          <div>
            <label className="text-xs font-semibold text-[var(--text-secondary)]">
              Target Segment Duration
            </label>
            <div className="mt-2 flex flex-wrap items-center gap-1.5">
              {PRESET_MINUTES.map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => setPresetMinutes(m)}
                  className={`rounded-xl border px-3 py-2 text-xs font-medium ${
                    presetMinutes === m
                      ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)]"
                      : "border-[var(--border)] bg-[var(--bg)] text-[var(--text-secondary)]"
                  }`}
                >
                  {m}m
                </button>
              ))}
              <button
                type="button"
                onClick={() => setPresetMinutes("custom")}
                className={`rounded-xl border px-3 py-2 text-xs font-medium ${
                  presetMinutes === "custom"
                    ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)]"
                    : "border-[var(--border)] bg-[var(--bg)] text-[var(--text-secondary)]"
                }`}
              >
                Custom
              </button>
              {presetMinutes === "custom" && (
                <div className="flex items-center gap-1">
                  <input
                    type="number"
                    min={1}
                    max={240}
                    value={customMinutes}
                    onChange={(e) => setCustomMinutes(e.target.value)}
                    aria-label="Custom segment minutes"
                    className="w-20 rounded-xl border border-[var(--border)] bg-[var(--bg)] px-2.5 py-1.5 text-xs"
                  />
                  <span className="text-xs text-[var(--text-secondary)]">min</span>
                </div>
              )}
            </div>
          </div>
        </div>

        {sourceTab === "youtube" ? (
          <form onSubmit={handleCreateYouTube} className="mt-5 space-y-4">
            <div className="grid gap-3 md:grid-cols-[1fr_180px_auto]">
              <input
                type="url"
                value={ytUrl}
                onChange={(e) => setYtUrl(e.target.value)}
                placeholder="https://www.youtube.com/watch?v=..."
                className="rounded-xl border border-[var(--border)] bg-[var(--bg)] px-4 py-2.5 text-sm outline-none focus:border-[var(--accent)]"
                required
              />
              <input
                type="number"
                min={1}
                max={1440}
                value={ytDurationMin}
                onChange={(e) => setYtDurationMin(e.target.value)}
                placeholder="Duration min (optional)"
                title="Optional fallback duration in minutes if public metadata omits length"
                className="rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3 py-2.5 text-xs outline-none focus:border-[var(--accent)]"
              />
              <button
                type="submit"
                disabled={creating}
                className="sf-pill-btn inline-flex items-center justify-center gap-2 bg-[var(--accent)] px-5 py-2.5 text-xs font-semibold text-white hover:bg-[var(--accent-hover)] disabled:opacity-60"
              >
                <Scissors className="h-3.5 w-3.5" />
                {creating ? "Analyzing..." : "Generate Study Clips"}
              </button>
            </div>
            <p className="flex items-start gap-2 rounded-xl border border-[var(--border)] bg-[var(--surface-muted)] px-3.5 py-2.5 text-xs text-[var(--text-secondary)]">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[var(--warning-fg)]" />
              <span>
                YouTube URLs provide AI/fixed segmentation and timestamp-bounded study playback only. Direct MP4 extraction from YouTube is disabled to respect copyright & Terms of Service. Switch to <strong>Upload Licensed Video</strong> to export downloadable MP4 clips.
              </span>
            </p>
          </form>
        ) : (
          <form onSubmit={handleUploadVideo} className="mt-5 space-y-4">
            <div className="grid gap-3 md:grid-cols-[1fr_1fr_auto]">
              <input
                type="text"
                value={uploadTitle}
                onChange={(e) => setUploadTitle(e.target.value)}
                placeholder="Course / Lecture Title (optional)"
                className="rounded-xl border border-[var(--border)] bg-[var(--bg)] px-4 py-2.5 text-sm outline-none focus:border-[var(--accent)]"
              />
              <label className="flex cursor-pointer items-center justify-between gap-2 rounded-xl border border-dashed border-[var(--border)] bg-[var(--bg)] px-4 py-2 text-xs text-[var(--text-secondary)] hover:border-[var(--accent)]">
                <span className="truncate">
                  {uploadFile ? `${uploadFile.name} (${formatBytes(uploadFile.size)})` : "Choose .mp4 / .mov / .webm / .mkv file"}
                </span>
                <Upload className="h-4 w-4 shrink-0 text-[var(--accent)]" />
                <input
                  type="file"
                  accept=".mp4,.mov,.webm,.mkv,.m4v,video/mp4,video/quicktime,video/webm,video/x-matroska"
                  className="hidden"
                  onChange={(e) => setUploadFile(e.target.files?.[0] || null)}
                />
              </label>
              <button
                type="submit"
                disabled={creating || !uploadFile}
                className="sf-pill-btn inline-flex items-center justify-center gap-2 bg-[var(--accent)] px-5 py-2.5 text-xs font-semibold text-white hover:bg-[var(--accent-hover)] disabled:opacity-60"
              >
                <Upload className="h-3.5 w-3.5" />
                {creating ? "Uploading & Probing..." : "Upload & Segment"}
              </button>
            </div>
            <p className="flex items-center gap-2 text-xs text-[var(--success-fg)]">
              <ShieldCheck className="h-4 w-4 shrink-0" />
              <span>
                Uploaded videos you own or hold rights to are inspected via FFprobe and support full FFmpeg A/V-synced MP4 segment exports.
              </span>
            </p>
          </form>
        )}
      </section>

      {/* Saved Clip Projects Strip */}
      {listLoading ? (
        <CardSkeleton count={2} />
      ) : projects && projects.length > 0 ? (
        <section className="space-y-2">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[var(--text-secondary)]">
              Your Video Clip Projects ({projects.length})
            </h2>
          </div>
          <div className="flex gap-3 overflow-x-auto pb-1">
            {projects.map((p) => {
              const selected = p.id === activeProjectId;
              return (
                <div
                  key={p.id}
                  onClick={() => setActiveProjectId(p.id)}
                  className={`sf-card flex min-w-[260px] max-w-[300px] shrink-0 cursor-pointer items-center justify-between gap-3 p-3.5 transition-colors ${
                    selected ? "border-[var(--accent)] bg-[var(--accent-soft)]/30" : ""
                  }`}
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5 text-[11px] font-medium text-[var(--text-secondary)]">
                      {p.source_type === "uploaded_video" ? (
                        <Film className="h-3.5 w-3.5 text-[var(--success-fg)]" />
                      ) : (
                        <Youtube className="h-3.5 w-3.5 text-[var(--accent)]" />
                      )}
                      <span className="font-mono">{p.total_duration_label}</span>
                      <span>· {p.segment_count} clips</span>
                    </div>
                    <p className="mt-0.5 truncate text-sm font-semibold">{p.title}</p>
                  </div>
                  <button
                    type="button"
                    aria-label="Delete clip project"
                    onClick={(e) => {
                      e.stopPropagation();
                      handleDeleteProject(p.id);
                    }}
                    className="rounded-lg p-1.5 text-[var(--text-secondary)] hover:bg-[var(--surface-muted)] hover:text-[var(--error-fg)]"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              );
            })}
          </div>
        </section>
      ) : (
        <section className="sf-card p-10 text-center">
          <Scissors className="mx-auto h-8 w-8 text-[var(--accent)]" />
          <h2 className="mt-3 text-base font-semibold">No video clip projects yet</h2>
          <p className="mt-1 text-xs text-[var(--text-secondary)]">
            Paste a YouTube lecture URL or upload a licensed video above to generate structured study segments.
          </p>
        </section>
      )}

      {/* Active Workspace */}
      {activeProjectId && (
        projectLoading || !project ? (
          <CardSkeleton count={3} />
        ) : (
          <div className="space-y-6">
            {/* Video Info + Re-segmentation Controls */}
            <section className="sf-card p-6">
              <div className="flex flex-col gap-5 lg:flex-row lg:items-start lg:justify-between">
                <div className="flex items-start gap-4">
                  {project.thumbnail_url ? (
                    <img
                      src={project.thumbnail_url}
                      alt={project.title}
                      className="h-20 w-32 shrink-0 rounded-xl border border-[var(--border)] object-cover"
                    />
                  ) : (
                    <div className="flex h-20 w-32 shrink-0 items-center justify-center rounded-xl border border-[var(--border)] bg-[var(--surface-muted)]">
                      <Film className="h-7 w-7 text-[var(--accent)]" />
                    </div>
                  )}
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2 text-xs">
                      {project.download_authorized ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-[var(--success-bg)] px-2.5 py-0.5 font-medium text-[var(--success-fg)]">
                          <ShieldCheck className="h-3 w-3" /> Authorized for MP4 Export
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 rounded-full bg-[var(--surface-muted)] px-2.5 py-0.5 font-medium text-[var(--text-secondary)]">
                          <Youtube className="h-3 w-3" /> Timestamp Study Mode (Download Restricted)
                        </span>
                      )}
                      <span className="font-mono text-[var(--text-secondary)]">
                        Total: {project.total_duration_label}
                      </span>
                      <span className="text-[var(--text-secondary)]">
                        · {project.segments.length} segments
                      </span>
                    </div>
                    <h2 className="mt-2 text-xl font-bold tracking-tight">{project.title}</h2>
                    <p className="mt-0.5 text-xs text-[var(--text-secondary)]">
                      {project.author_or_channel || project.source_file_name || "Study source"}
                      {project.source_file_size_bytes
                        ? ` · ${formatBytes(project.source_file_size_bytes)}`
                        : ""}
                    </p>
                  </div>
                </div>

                {/* Live Re-Segmentation Controls */}
                <div className="flex flex-wrap items-center gap-2 rounded-xl border border-[var(--border)] bg-[var(--bg)] p-3">
                  <select
                    value={editMode}
                    onChange={(e) => setEditMode(e.target.value as "fixed" | "ai_topic")}
                    aria-label="Segmentation mode"
                    className="rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1.5 text-xs font-medium"
                  >
                    <option value="fixed">Fixed Intervals</option>
                    <option value="ai_topic">AI Topic Chapters</option>
                  </select>
                  <select
                    value={String(editPresetMin)}
                    onChange={(e) =>
                      setEditPresetMin(e.target.value === "custom" ? "custom" : Number(e.target.value))
                    }
                    aria-label="Segment duration selector"
                    className="rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1.5 text-xs font-medium"
                  >
                    {PRESET_MINUTES.map((m) => (
                      <option key={m} value={m}>
                        {m} Minutes
                      </option>
                    ))}
                    <option value="custom">Custom Duration</option>
                  </select>
                  {editPresetMin === "custom" && (
                    <input
                      type="number"
                      min={1}
                      max={240}
                      value={editCustomMin}
                      onChange={(e) => setEditCustomMin(e.target.value)}
                      className="w-16 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2 py-1.5 text-xs"
                    />
                  )}
                  <button
                    type="button"
                    disabled={resegmenting}
                    onClick={handleRegenerateSegments}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--accent)] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[var(--accent-hover)] disabled:opacity-60"
                  >
                    <RefreshCw className={`h-3.5 w-3.5 ${resegmenting ? "animate-spin" : ""}`} />
                    Apply
                  </button>
                </div>
              </div>

              {!project.download_authorized && project.export_blocked_reason && (
                <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--border)] bg-[var(--surface-muted)] px-4 py-3 text-xs">
                  <p className="text-[var(--text-secondary)]">{project.export_blocked_reason}</p>
                  {project.source_url && (
                    <a
                      href={
                        activeSegment
                          ? `${project.source_url}${project.source_url.includes("?") ? "&" : "?"}t=${activeSegment.start_sec}s`
                          : project.source_url
                      }
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-[var(--border)] bg-[var(--surface)] px-3 py-1.5 font-medium text-[var(--accent)] hover:border-[var(--accent)]"
                    >
                      Open on YouTube <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                </div>
              )}
            </section>

            {/* Real Segment Preview Player */}
            {activeSegment && (
              <section className="sf-card p-6">
                <div className="flex flex-wrap items-center justify-between gap-3 pb-4">
                  <div>
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-[var(--accent)]">
                      Active Segment Preview ({activeSegmentIndex + 1} of {project.segments.length})
                    </span>
                    <h3 className="text-base font-bold">{activeSegment.title}</h3>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      disabled={activeSegmentIndex <= 0}
                      onClick={() =>
                        activeSegmentIndex > 0 &&
                        seekToSegment(project.segments[activeSegmentIndex - 1])
                      }
                      className="inline-flex items-center gap-1 rounded-lg border border-[var(--border)] px-3 py-1.5 text-xs font-medium disabled:opacity-40"
                    >
                      <ChevronLeft className="h-3.5 w-3.5" /> Prev
                    </button>
                    <button
                      type="button"
                      disabled={activeSegmentIndex >= project.segments.length - 1}
                      onClick={() =>
                        activeSegmentIndex < project.segments.length - 1 &&
                        seekToSegment(project.segments[activeSegmentIndex + 1])
                      }
                      className="inline-flex items-center gap-1 rounded-lg border border-[var(--border)] px-3 py-1.5 text-xs font-medium disabled:opacity-40"
                    >
                      Next <ChevronRight className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>

                {project.source_type === "uploaded_video" ? (
                  <div className="space-y-3">
                    <video
                      ref={videoRef}
                      controls
                      preload="metadata"
                      src={`${API_BASE}/clips/projects/${project.id}/stream`}
                      onPlay={() => setVideoPlaying(true)}
                      onPause={() => setVideoPlaying(false)}
                      onTimeUpdate={handleVideoTimeUpdate}
                      onLoadedMetadata={() => {
                        if (videoRef.current) {
                          setVideoActualDur(Math.round(videoRef.current.duration || 0));
                          videoRef.current.currentTime = activeSegment.start_sec;
                        }
                      }}
                      className="aspect-video w-full rounded-xl border border-[var(--border)] bg-black"
                    />
                    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--border)] bg-[var(--bg)] px-4 py-2.5 text-xs">
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => {
                            if (!videoRef.current) return;
                            if (videoRef.current.paused) {
                              if (
                                videoRef.current.currentTime < activeSegment.start_sec ||
                                videoRef.current.currentTime >= activeSegment.end_sec
                              ) {
                                videoRef.current.currentTime = activeSegment.start_sec;
                              }
                              videoRef.current.play().catch(() => {});
                            } else {
                              videoRef.current.pause();
                            }
                          }}
                          className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--accent)] px-3 py-1.5 font-semibold text-white"
                        >
                          {videoPlaying ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
                          {videoPlaying ? "Pause" : "Play Segment"}
                        </button>
                        <button
                          type="button"
                          onClick={() => seekToSegment(activeSegment, false)}
                          className="rounded-lg border border-[var(--border)] px-3 py-1.5 font-medium hover:bg-[var(--surface-muted)]"
                        >
                          Seek to {activeSegment.start_label}
                        </button>
                      </div>
                      <div className="flex items-center gap-3 font-mono text-[var(--text-secondary)]">
                        <span>
                          Window: {activeSegment.start_label} – {activeSegment.end_label}
                        </span>
                        <span>Current: {formatDurationSeconds(videoCurrentSec) || "0:00"}</span>
                        {videoActualDur !== null && (
                          <span>Verified stream: {formatDurationSeconds(videoActualDur)}</span>
                        )}
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="space-y-3">
                    {project.external_video_id ? (
                      <div className="aspect-video overflow-hidden rounded-xl border border-[var(--border)] bg-black">
                        <iframe
                          key={`${project.external_video_id}-${activeSegment.start_sec}-${activeSegment.end_sec}`}
                          src={`https://www.youtube.com/embed/${project.external_video_id}?start=${activeSegment.start_sec}&end=${activeSegment.end_sec}&rel=0`}
                          title={activeSegment.title}
                          allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
                          allowFullScreen
                          className="h-full w-full"
                        />
                      </div>
                    ) : (
                      <div className="rounded-xl border border-[var(--border)] bg-[var(--surface-muted)] p-6 text-center text-xs text-[var(--text-secondary)]">
                        Embedded player unavailable for this source URL.
                      </div>
                    )}
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--text-secondary)]">
                      <span className="font-mono">
                        Segment window: {activeSegment.start_label} – {activeSegment.end_label} ({activeSegment.duration_label})
                      </span>
                      <p>{activeSegment.topic_summary}</p>
                    </div>
                  </div>
                )}
              </section>
            )}

            {/* Segment Selection Grid */}
            <section className="sf-card p-6">
              <div className="flex flex-wrap items-center justify-between gap-3 pb-4">
                <div>
                  <h3 className="text-base font-bold">Study Segments ({project.segments.length})</h3>
                  <p className="text-xs text-[var(--text-secondary)]">
                    Select one or multiple segments to preview timestamps or export offline MP4 study clips.
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() =>
                      setSelectedSegmentIds(
                        selectedSegmentIds.length === project.segments.length
                          ? []
                          : project.segments.map((s) => s.id)
                      )
                    }
                    className="rounded-lg border border-[var(--border)] px-3 py-1.5 text-xs font-medium hover:bg-[var(--surface-muted)]"
                  >
                    {selectedSegmentIds.length === project.segments.length ? "Clear All" : "Select All"}
                  </button>
                  <button
                    type="button"
                    disabled={selectedSegmentIds.length === 0 || exporting || !project.download_authorized}
                    onClick={() => handleExportSegments(selectedSegmentIds)}
                    title={
                      project.download_authorized
                        ? "Export selected segments as individual MP4 files"
                        : "MP4 export requires an authorized uploaded video file"
                    }
                    className="sf-pill-btn inline-flex items-center gap-1.5 bg-[var(--accent)] px-4 py-1.5 text-xs font-semibold text-white hover:bg-[var(--accent-hover)] disabled:opacity-45"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Export Selected ({selectedSegmentIds.length})
                  </button>
                </div>
              </div>

              <div className="grid gap-3 md:grid-cols-2">
                {project.segments.map((seg) => {
                  const isSelected = selectedSegmentIds.includes(seg.id);
                  const isActive = activeSegment?.id === seg.id;
                  return (
                    <div
                      key={seg.id}
                      className={`flex flex-col justify-between rounded-xl border p-4 transition-colors ${
                        isActive
                          ? "border-[var(--accent)] bg-[var(--accent-soft)]/25"
                          : "border-[var(--border)] bg-[var(--bg)]"
                      }`}
                    >
                      <div>
                        <div className="flex items-start justify-between gap-2">
                          <button
                            type="button"
                            onClick={() => toggleSelectSegment(seg.id)}
                            className="flex items-start gap-2.5 text-left"
                          >
                            {isSelected ? (
                              <CheckSquare className="mt-0.5 h-4 w-4 shrink-0 text-[var(--accent)]" />
                            ) : (
                              <Square className="mt-0.5 h-4 w-4 shrink-0 text-[var(--text-secondary)]" />
                            )}
                            <div>
                              <p className="text-sm font-semibold">{seg.title}</p>
                              <div className="mt-1 flex flex-wrap items-center gap-2 font-mono text-[11px] text-[var(--text-secondary)]">
                                <span className="rounded bg-[var(--surface-muted)] px-2 py-0.5 text-[var(--accent)]">
                                  {seg.start_label} – {seg.end_label}
                                </span>
                                <span>{Math.max(1, Math.round(seg.duration_sec / 60))} min ({seg.duration_label})</span>
                              </div>
                            </div>
                          </button>
                        </div>

                        <p className="mt-2.5 text-xs leading-relaxed text-[var(--text-secondary)]">
                          {seg.topic_summary}
                        </p>

                        {seg.key_concepts.length > 0 && (
                          <div className="mt-2.5 flex flex-wrap gap-1.5">
                            {seg.key_concepts.map((concept) => (
                              <span
                                key={concept}
                                className="rounded-full border border-[var(--border)] px-2 py-0.5 text-[10px] font-medium text-[var(--text-secondary)]"
                              >
                                {concept}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>

                      <div className="mt-4 flex items-center justify-end gap-2 border-t border-[var(--border)] pt-3">
                        <button
                          type="button"
                          onClick={() => seekToSegment(seg, true)}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] px-3 py-1.5 text-xs font-medium hover:border-[var(--accent)]"
                        >
                          <Play className="h-3.5 w-3.5 text-[var(--accent)]" /> Preview
                        </button>
                        <button
                          type="button"
                          disabled={!project.download_authorized || exporting}
                          onClick={() => handleExportSegments([seg.id])}
                          title={
                            project.download_authorized
                              ? "Clip and download this segment as MP4"
                              : "Direct MP4 download disabled for YouTube sources"
                          }
                          className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--accent)] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[var(--accent-hover)] disabled:cursor-not-allowed disabled:opacity-45"
                        >
                          <Download className="h-3.5 w-3.5" /> Download MP4
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>

            {/* Export Jobs & Downloads */}
            <section className="sf-card p-6">
              <div className="flex flex-wrap items-center justify-between gap-3 pb-4">
                <div>
                  <h3 className="text-base font-bold">Exported Study Clips</h3>
                  <p className="text-xs text-[var(--text-secondary)]">
                    Generated MP4 clips remain available until expiration and are automatically cleaned up afterwards.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={handleCleanupExpired}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] px-3 py-1.5 text-xs font-medium hover:bg-[var(--surface-muted)]"
                >
                  <Trash2 className="h-3.5 w-3.5" /> Clean Up Expired
                </button>
              </div>

              {project.exports.length === 0 ? (
                <p className="rounded-xl border border-dashed border-[var(--border)] p-6 text-center text-xs text-[var(--text-secondary)]">
                  No clip exports yet. {project.download_authorized ? "Click Download MP4 on any segment above to generate an independent video clip." : "Upload an authorized video file to generate downloadable MP4 clips."}
                </p>
              ) : (
                <div className="space-y-2.5">
                  {project.exports.map((job) => (
                    <div
                      key={job.id}
                      className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--border)] bg-[var(--bg)] p-4"
                    >
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-sm font-semibold">{job.title}</span>
                          <span
                            className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-medium capitalize ${
                              job.status === "completed"
                                ? "bg-[var(--success-bg)] text-[var(--success-fg)]"
                                : job.status === "failed"
                                  ? "bg-red-500/10 text-[var(--error-fg)]"
                                  : "bg-[var(--accent-soft)] text-[var(--accent)]"
                            }`}
                          >
                            {job.status === "completed" && <CheckCircle2 className="h-3 w-3" />}
                            {job.status} ({job.progress_percent}%)
                          </span>
                        </div>
                        <p className="mt-1 font-mono text-[11px] text-[var(--text-secondary)]">
                          {job.start_label} – {job.end_label}
                          {job.output_file_size_bytes ? ` · ${formatBytes(job.output_file_size_bytes)}` : ""}
                        </p>
                        {job.error_message && (
                          <p className="mt-1 text-xs text-[var(--error-fg)]">{job.error_message}</p>
                        )}
                      </div>

                      <div className="flex items-center gap-2">
                        {job.status === "completed" && (
                          <a
                            href={`${API_BASE}/clips/exports/${job.id}/download`}
                            className="sf-pill-btn inline-flex items-center gap-1.5 bg-[var(--accent)] px-4 py-1.5 text-xs font-semibold text-white hover:bg-[var(--accent-hover)]"
                          >
                            <Download className="h-3.5 w-3.5" /> Save MP4
                          </a>
                        )}
                        <button
                          type="button"
                          onClick={() => handleDeleteExport(job.id)}
                          aria-label="Remove export"
                          className="rounded-lg border border-[var(--border)] p-2 text-[var(--text-secondary)] hover:text-[var(--error-fg)]"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>
        )
      )}
    </div>
  );
}

export default function StudyClipsPage() {
  return (
    <Suspense fallback={<CardSkeleton count={3} />}>
      <StudyClipsContent />
    </Suspense>
  );
}
