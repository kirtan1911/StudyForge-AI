"use client";

import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Download, FileText, Pin, Search, Trash2 } from "lucide-react";
import { API_BASE, apiRequest, formatDurationSeconds } from "@/shared/lib/api";
import { CardSkeleton } from "@/shared/components/Skeletons";

interface NotesPayload {
  notes: Array<{
    id: string;
    course_title: string;
    note_type: string;
    title: string;
    content: string;
    is_pinned: boolean;
    updated_at: string;
  }>;
  timestamp_notes: Array<{
    id: string;
    course_title: string;
    timestamp_sec: number;
    content: string;
  }>;
}

export default function NotesWorkspacePage() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [debouncedQ, setDebouncedQ] = useState("");
  const [noteType, setNoteType] = useState("");

  useEffect(() => {
    const t = setTimeout(() => setDebouncedQ(search), 300);
    return () => clearTimeout(t);
  }, [search]);

  const { data, isLoading } = useQuery({
    queryKey: ["notes-list", debouncedQ, noteType],
    queryFn: () => {
      const qs = new URLSearchParams();
      if (debouncedQ) qs.set("q", debouncedQ);
      if (noteType) qs.set("note_type", noteType);
      return apiRequest<NotesPayload>(`/notes?${qs.toString()}`);
    },
  });

  const togglePin = async (id: string, current: boolean) => {
    await apiRequest(`/notes/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ is_pinned: !current }),
    });
    queryClient.invalidateQueries({ queryKey: ["notes-list"] });
  };

  const deleteNote = async (id: string) => {
    await apiRequest(`/notes/${id}`, { method: "DELETE" });
    toast.success("Note removed");
    queryClient.invalidateQueries({ queryKey: ["notes-list"] });
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Study Notes</h1>
          <p className="text-sm text-[var(--text-secondary)]">
            Search, pin, edit, and export AI-generated and personal timestamped notes.
          </p>
        </div>
        <a
          href={`${API_BASE}/notes/export/markdown`}
          className="sf-pill-btn inline-flex items-center gap-2 border border-[var(--border)] bg-[var(--surface)] px-4 py-2 text-xs font-semibold hover:bg-[var(--surface-muted)]"
        >
          <Download className="h-4 w-4" /> Export Markdown
        </a>
      </div>

      <div className="flex flex-col gap-3 sm:flex-row">
        <div className="relative flex-1">
          <Search className="absolute left-3.5 top-3 h-4 w-4 text-[var(--text-secondary)]" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search notes..."
            className="w-full rounded-xl border border-[var(--border)] bg-[var(--surface)] py-2.5 pl-10 pr-4 text-sm outline-none focus:border-[var(--accent)]"
          />
        </div>
        <select
          value={noteType}
          onChange={(e) => setNoteType(e.target.value)}
          aria-label="Filter note type"
          className="rounded-xl border border-[var(--border)] bg-[var(--surface)] px-4 py-2.5 text-sm"
        >
          <option value="">All note types</option>
          <option value="personal">Personal</option>
          <option value="summary">Summary</option>
          <option value="key_point">Key Points</option>
          <option value="revision">Revision</option>
        </select>
      </div>

      {isLoading ? (
        <CardSkeleton count={3} />
      ) : !data?.notes.length && !data?.timestamp_notes.length ? (
        <div className="sf-card p-10 text-center">
          <FileText className="mx-auto h-10 w-10 text-[var(--accent)]" />
          <p className="mt-3 font-semibold">No notes found</p>
          <p className="mt-1 text-xs text-[var(--text-secondary)]">
            Notes generated during course creation or written inside lessons appear here.
          </p>
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {data.notes.map((n) => (
            <div key={n.id} className="sf-card p-5">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <span className="rounded-full bg-[var(--accent-soft)] px-2.5 py-0.5 text-[11px] font-medium capitalize text-[var(--accent)]">
                    {n.note_type.replace("_", " ")}
                  </span>
                  <h2 className="mt-2 text-base font-semibold">{n.title}</h2>
                  <p className="text-xs text-[var(--text-secondary)]">{n.course_title}</p>
                </div>
                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    onClick={() => togglePin(n.id, n.is_pinned)}
                    aria-label="Pin note"
                    className={`rounded-lg p-1.5 ${
                      n.is_pinned ? "text-[var(--accent)]" : "text-[var(--text-secondary)]"
                    }`}
                  >
                    <Pin className="h-4 w-4" />
                  </button>
                  <button
                    type="button"
                    onClick={() => deleteNote(n.id)}
                    aria-label="Delete note"
                    className="rounded-lg p-1.5 text-[var(--text-secondary)] hover:text-[var(--error-fg)]"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
              <p className="mt-3 whitespace-pre-line text-sm text-[var(--text-secondary)]">{n.content}</p>
            </div>
          ))}

          {data.timestamp_notes.map((tn) => (
            <div key={tn.id} className="sf-card p-5">
              <div className="flex items-center justify-between">
                <span className="rounded-full bg-[var(--accent-soft)] px-2.5 py-0.5 font-mono text-xs font-medium text-[var(--accent)]">
                  {formatDurationSeconds(tn.timestamp_sec)}
                </span>
                <span className="text-xs text-[var(--text-secondary)]">{tn.course_title}</span>
              </div>
              <p className="mt-3 text-sm">{tn.content}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
