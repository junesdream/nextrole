// The charts of the analytics page. No hooks.
import type { ReactNode } from "react";

import { BarChart, type Group } from "@/components/analytics/bar-chart";
import type { Report, Row } from "@/lib/analytics-api";

const RECOVERY_TYPES = ["error", "retry", "fallback"]; // analytics.RECOVERY_TYPES
const LATENCY_KINDS = ["LLM call", "Tool", "Analysis step"];

const unique = (rows: Row[], key: string) => [
  ...new Set(rows.map((r) => String(r[key]))),
];

// One group per `group` value, one bar per row of that group
function grouped(rows: Row[], group: string, series: string, value: string): Group[] {
  return unique(rows, group).map((label) => ({
    label,
    bars: rows
      .filter((r) => String(r[group]) === label)
      .map((r) => ({ series: String(r[series]), value: Number(r[value]) })),
  }));
}

const ranked = (rows: Row[], label: string, value: string): Group[] =>
  rows.map((r) => ({
    label: String(r[label]),
    bars: [{ series: value, value: Number(r[value]) }],
  }));

function Section({ title, empty, rows, children }: {
  title: string;
  empty: string;
  rows: Row[];
  children: ReactNode;
}) {
  return (
    <section className="min-w-0 space-y-3">
      <h2 className="text-lg font-semibold">{title}</h2>
      {rows.length === 0 ? <p className="text-muted-foreground">{empty}</p> : children}
    </section>
  );
}

function Kpis({ kpis: k }: { kpis: Report["kpis"] }) {
  const items = [
    ["Requests", String(k.requests), "User actions that passed the rate limit and budget."],
    ["Total cost", `USD ${k.total_cost.toFixed(4)}`, "LLM calls only (embeddings not counted)."],
    ["Avg cost per answer", `USD ${k.avg_cost_per_answer.toFixed(4)}`, ""],
    ["Avg latency", `${k.avg_latency_s.toFixed(1)} s`, "Per LLM call."],
    ["Error rate", `${Math.round(k.error_rate * 100)}%`, "Share of requests with at least one error."],
    ["Guard blocks", String(k.guard_blocks), `Rate limit / budget blocks: ${k.rate_limits}`],
  ];
  return (
    <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3">
      {items.map(([label, value, title]) => (
        <div key={label} title={title || undefined}>
          <dt className="text-muted-foreground">{label}</dt>
          <dd className="text-xl font-semibold">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

export function ReportView({ report, models }: { report: Report; models: string[] }) {
  const blocks = unique(report.blocks, "block").sort();

  return (
    <div className="space-y-8">
      <Kpis kpis={report.kpis} />
      <Section title="Cost and calls per day" empty="No LLM calls in this range." rows={report.cost_per_day}>
        <div className="grid gap-4 sm:grid-cols-2">
          <BarChart title="Cost (USD)" series={models} format={(v) => v.toFixed(4)}
            groups={grouped(report.cost_per_day, "date", "model", "cost")} />
          <BarChart title="LLM calls" series={models}
            groups={grouped(report.cost_per_day, "date", "model", "calls")} />
        </div>
      </Section>
      <Section title="Latency per step" empty="No timed steps in this range." rows={report.latency}>
        <BarChart title="Average latency (seconds)" series={LATENCY_KINDS} format={(v) => v.toFixed(2)}
          groups={grouped(report.latency, "step", "kind", "avg_s")} />
      </Section>
      <div className="grid gap-4 sm:grid-cols-2">
        <Section title="Tool usage" empty="The agent used no tools in this range." rows={report.tools}>
          <BarChart title="Calls" groups={ranked(report.tools, "tool", "calls")} />
        </Section>
        <Section title="Languages" empty="No requests in this range." rows={report.languages}>
          <BarChart title="Requests" groups={ranked(report.languages, "language", "requests")} />
        </Section>
      </div>
      <Section title="Top matched occupations"
        empty="No occupation matches yet (analysis or get_occupation_requirements)." rows={report.occupations}>
        <BarChart title="Matches" groups={ranked(report.occupations, "occupation", "matches")} />
      </Section>
      <Section title="Guard and rate limit blocks" empty="No blocked requests in this range." rows={report.blocks}>
        <BarChart title="Blocks" series={blocks} groups={grouped(report.blocks, "date", "block", "count")} />
      </Section>
      <Section title="Failures, retries and fallbacks" empty="No failures in this range." rows={report.recovery}>
        <BarChart title="Events" series={RECOVERY_TYPES}
          groups={grouped(report.recovery, "date", "event", "count")} />
      </Section>
      <Section title="Live updates" empty="No live update runs in this range." rows={report.live_runs}>
        <BarChart title="Ads" series={["new", "updated"]}
          groups={report.live_runs.map((r, i) => ({
            // Two runs can start in the same minute
            label: `${r.run}${report.live_runs.findIndex((o) => o.run === r.run) < i ? ` (${i + 1})` : ""}`,
            bars: [
              { series: "new", value: Number(r.new) },
              { series: "updated", value: Number(r.updated) },
            ],
          }))} />
        <details>
          <summary className="cursor-pointer">Runs as table</summary>
          <Table rows={report.live_runs} />
        </details>
      </Section>
    </div>
  );
}

export function Table({ rows }: { rows: Row[] }) {
  const columns = Object.keys(rows[0] ?? {});
  return (
    <div className="overflow-auto">
      <table className="w-full text-left">
        <thead>
          <tr className="border-b">
            {columns.map((c) => (
              <th key={c} className="px-2 py-1">{c}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i} className="border-b tabular-nums">
              {columns.map((c) => (
                <td key={c} className="px-2 py-1">{row[c] ?? "–"}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function RagQuality({ rows }: { rows: Row[] }) {
  // Latency has another unit: table only, so the bars share one 0–1 scale
  const metrics = Object.keys(rows[0] ?? {}).filter(
    (c) => c !== "strategy" && c !== "avg latency (s)",
  );
  return (
    <Section title="RAG quality" empty="No results found in docs/rag-evaluation.md." rows={rows}>
      <p className="text-muted-foreground">
        Offline evaluation, 8 questions (docs/rag-evaluation.md). Higher is better except latency.
      </p>
      <Table rows={rows} />
      <BarChart title="Score" max={1} series={unique(rows, "strategy")} format={(v) => v.toFixed(2)}
        groups={metrics.map((metric) => ({
          label: metric,
          bars: rows.map((r) => ({ series: String(r.strategy), value: Number(r[metric]) })),
        }))} />
    </Section>
  );
}
