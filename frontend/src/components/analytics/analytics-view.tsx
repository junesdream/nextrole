"use client";

import { useEffect, useState } from "react";

import { RagQuality, ReportView } from "@/components/analytics/report";
import { useAuth } from "@/components/auth-provider";
import { getAnalytics, type Analytics, type Filter } from "@/lib/analytics-api";
import { ApiError } from "@/lib/api";

const ALL: Filter = { start: "", end: "", models: null };
const DATE = "block h-8 rounded-lg border border-input bg-transparent px-2";

export function AnalyticsView() {
  const { refresh } = useAuth();
  const [filter, setFilter] = useState<Filter>(ALL);
  // null while loading
  const [data, setData] = useState<Analytics | null>(null);
  const [error, setError] = useState("");

  // Runs again when the filter changes or the page is shown; the old answer is then ignored
  useEffect(() => {
    let active = true;
    getAnalytics(filter).then(
      (loaded) => {
        if (!active) return;
        setData(loaded);
        setError("");
      },
      (e: unknown) => {
        if (!active) return;
        if (e instanceof ApiError && e.status === 401) refresh();
        setError(e instanceof Error ? e.message : "Something went wrong.");
      },
    );
    return () => {
      active = false;
    };
  }, [filter, refresh]);

  const selected = filter.models ?? data?.models ?? [];
  const toggle = (model: string) =>
    setFilter({
      ...filter,
      models: selected.includes(model)
        ? selected.filter((m) => m !== model)
        : [...selected, model],
    });

  return (
    <>
      <p className="text-muted-foreground">
        Usage, cost and quality of NextRole from logs/events.jsonl. Events hold
        only metadata (no CV text, questions or answers); users appear as a hash.
      </p>
      {error && (
        <p role="alert" className="text-destructive">
          {error}
        </p>
      )}
      {!data && !error && <p className="text-muted-foreground">Loading…</p>}
      {data && !data.first && (
        <p>
          No events yet. Use the Chat, Skill gap, Learning plan, Knowledge base
          or Live updates page, then come back here.
        </p>
      )}
      {data?.first && (
        <div className="flex flex-wrap items-end gap-4">
          {(["start", "end"] as const).map((key) => (
            <label key={key}>
              {key === "start" ? "From" : "To"}
              <input
                type="date"
                className={DATE}
                min={data.first ?? undefined}
                max={data.last ?? undefined}
                value={filter[key] || (key === "start" ? data.first : data.last) || ""}
                onChange={(e) => setFilter({ ...filter, [key]: e.target.value })}
              />
            </label>
          ))}
          <fieldset className="flex flex-wrap gap-x-3 gap-y-1">
            <legend className="mb-1">Model</legend>
            {data.models.map((model) => (
              <label key={model} className="flex items-center gap-1.5">
                <input
                  type="checkbox"
                  className="accent-primary"
                  checked={selected.includes(model)}
                  onChange={() => toggle(model)}
                />
                {model}
              </label>
            ))}
          </fieldset>
        </div>
      )}
      {data?.first && !data.report && <p>No events for this filter.</p>}
      {data?.report && <ReportView report={data.report} models={data.models} />}
      {data && <RagQuality rows={data.rag} />}
    </>
  );
}
