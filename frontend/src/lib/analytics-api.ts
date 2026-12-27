// Analytics endpoint (login required).
import { request } from "@/lib/api";

export type Row = Record<string, string | number | null>;

export type Report = {
  kpis: {
    requests: number;
    total_cost: number;
    avg_cost_per_answer: number;
    avg_latency_s: number;
    error_rate: number;
    guard_blocks: number;
    rate_limits: number;
  };
  cost_per_day: Row[];
  latency: Row[];
  tools: Row[];
  languages: Row[];
  occupations: Row[];
  blocks: Row[];
  recovery: Row[];
  live_runs: Row[];
};

export type Analytics = {
  models: string[];
  first: string | null;
  last: string | null;
  report: Report | null;
  rag: Row[];
};

export type Filter = {
  start: string;
  end: string;
  models: string[] | null; // null: all
};

export function getAnalytics({ start, end, models }: Filter) {
  const query = new URLSearchParams();
  if (start) query.set("start", start);
  if (end) query.set("end", end);
  // An empty "model" means that no model is selected
  if (models) (models.length ? models : [""]).forEach((m) => query.append("model", m));
  return request<Analytics>(`/analytics?${query}`);
}
