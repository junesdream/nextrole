// Live update endpoints. Status and schedule are public, a run needs a login.
import { postJson, request, streamPaid } from "@/lib/api";
import type { Progress } from "@/lib/progress";

export type Schedule = {
  enabled: boolean;
  interval_minutes: number;
  target_role: string;
};

export type DigestItem = {
  title: string;
  url: string;
  company: string;
  esco_label: string;
  distance: number;
};

export type RunRecord = {
  time: string;
  finished: string;
  trigger: "schedule" | "manual";
  status: "ok" | "partial" | "error";
  target_role: string;
  fetched: number;
  it_jobs: number;
  new: number;
  updated: number;
  unchanged: number;
  duplicates: number;
  errors: string[];
  digest: DigestItem[];
};

export type LiveStatus = {
  schedule: Schedule;
  intervals: Record<string, string>; // minutes -> label
  runs: RunRecord[]; // newest first
  next_run: string | null; // null: paused
  due_now: boolean;
  worker_seen_s: number | null;
  worker_running: boolean;
  worker_command: string;
  collection: string;
  max_pages: number;
};

export const liveApi = {
  status: () => request<LiveStatus>("/live-updates"),
  saveSchedule: (schedule: Schedule) =>
    postJson<LiveStatus>("/live-updates/schedule", schedule, "PUT"),
  cancelSchedule: () =>
    request<LiveStatus>("/live-updates/schedule", { method: "DELETE" }),
  run: (onProgress: (progress: Progress) => void) =>
    streamPaid<RunRecord>("/live-updates/run", undefined, onProgress),
};

// "2026-12-27 14:05" in the browser's time zone
export function formatTime(value: string): string {
  return new Date(value).toLocaleString("sv-SE").slice(0, 16);
}
