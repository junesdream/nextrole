"use client";

import Link from "next/link";

import { RunCounts, RunHistory } from "@/components/live-updates/run-history";
import { ScheduleForm } from "@/components/live-updates/schedule-form";
import { useLiveUpdates } from "@/components/live-updates/use-live-updates";
import { LiveProgress } from "@/components/progress/live-progress";
import { Button } from "@/components/ui/button";
import { formatTime, type LiveStatus } from "@/lib/live-api";

function Worker({ status }: { status: LiveStatus }) {
  const seen = status.worker_seen_s;
  const next = !status.next_run
    ? "paused"
    : status.due_now
      ? "due now (at the worker's next check)"
      : formatTime(status.next_run);
  const worker = status.worker_running
    ? `🟢 running (seen ${Math.round(seen ?? 0)} s ago)`
    : `🔴 not running (last seen: ${seen === null ? "never" : `${Math.round(seen / 60)} min ago`})`;

  return (
    <div className="space-y-1">
      <p>
        <strong>Next run:</strong> {next}
      </p>
      <p>
        <strong>Worker:</strong> {worker}
      </p>
      {status.schedule.enabled && !status.worker_running && (
        <p>
          Scheduled runs only happen while the worker runs. Start it in a
          terminal: <code>{status.worker_command}</code>
        </p>
      )}
    </div>
  );
}

// Public: without a login the status has no roles or digests, and nothing can be changed
export default function LiveUpdatesPage() {
  const {
    loggedIn, status, profileRole, record, busy, progress, error, notice,
    updateNow, saveSchedule, cancelSchedule,
  } = useLiveUpdates();

  return (
    <div className="w-full max-w-3xl space-y-6 text-sm">
      <div>
        <h1 className="text-2xl font-semibold">Live updates</h1>
        <p className="mt-1">
          Live jobs from{" "}
          <a href="https://www.arbeitnow.com" className="text-primary underline">
            Arbeitnow
          </a>{" "}
          – current, real IT job ads (mostly Germany/EU). They are stored in the
          separate collection {status?.collection ?? "live_postings"}; the
          synthetic JobSet ads stay the main knowledge base.
        </p>
      </div>

      <p aria-live="polite">{notice}</p>
      {error && (
        <p role="alert" className="text-destructive">
          {error}
        </p>
      )}
      {!status && !error && <p className="text-muted-foreground">Loading…</p>}

      {status && (
        <>
          <section className="space-y-3">
            <h2 className="text-lg font-semibold">Update now</h2>
            <p className="text-muted-foreground">
              Fetches up to {status.max_pages} pages (300 ads each), keeps IT
              ads (title/tags), assigns an occupation by majority vote over the
              JobSet ads and saves new or changed ads.
            </p>
            <Button size="lg" disabled={busy || !loggedIn} onClick={updateNow}>
              {busy ? "Working…" : "Update now"}
            </Button>
            {!loggedIn && (
              <p className="text-muted-foreground">
                <Link href="/login" className="text-primary underline">
                  Log in
                </Link>{" "}
                to start an update. It counts toward your limits.
              </p>
            )}
            {progress && (
              <LiveProgress progress={progress} label={progress.text || "Starting..."} />
            )}
            {record && <RunCounts record={record} />}
          </section>

          <section className="space-y-3">
            <h2 className="text-lg font-semibold">Schedule</h2>
            <ScheduleForm
              key={JSON.stringify(status.schedule)}
              status={status}
              profileRole={profileRole}
              busy={busy || !loggedIn}
              onSave={saveSchedule}
              onCancel={cancelSchedule}
            />
            {!loggedIn && (
              <p className="text-muted-foreground">
                Log in to change the schedule and to see target roles and
                digests.
              </p>
            )}
            <Worker status={status} />
          </section>

          <section className="space-y-3">
            <h2 className="text-lg font-semibold">Run history</h2>
            <RunHistory runs={status.runs} />
          </section>
        </>
      )}
      <p className="text-muted-foreground">
        Live jobs from{" "}
        <a href="https://www.arbeitnow.com" className="underline">
          Arbeitnow
        </a>{" "}
        (free public job board API).
      </p>
    </div>
  );
}
