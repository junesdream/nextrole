// Types and calls of the learning plan endpoints
import { aiStore } from "@/lib/ai";
import {
  API_URL,
  ApiError,
  errorMessage,
  postJson,
  postPaid,
  request,
  streamPaid,
  type AdEvidence,
  type CoveredSkill,
  type JobSource,
  type OccupationGap,
} from "@/lib/api";
import type { Progress } from "@/lib/progress";

export type GitHubIssue = {
  number: number;
  url: string;
  title: string;
  created: boolean; // false: the issue already existed
};

export type PlanStep = {
  skill: string;
  duration_weeks: number;
  why: string;
  action: string;
  deliverables: string[];
  evidence: string;
  ads: AdEvidence[];
  resources: { title: string; url: string }[];
  issue_title: string;
  issue_body: string;
  issue: GitHubIssue | null;
  same_issue_as: number | null;
};

export type PlanResult = OccupationGap & {
  votes: Record<string, number>;
  comparisons: OccupationGap[];
  covered: CoveredSkill[];
  sources: JobSource[];
  score_label: string;
  plan_id: string;
  plan_occupation: string;
  focus: string[];
  planned_skills: string[];
  left_out: string[];
  coverage_note: string | null;
  summary: string;
  steps: PlanStep[];
};

export type PlanView = {
  target_role: string;
  language: string;
  profile_changed: boolean;
  run_steps: {
    name: string;
    status: "done" | "failed" | "not run";
    seconds: number | null;
  }[];
  error: {
    message: string;
    retryable: boolean;
    focus: string[];
    occupation: string | null;
  } | null;
  result: PlanResult | null;
  max_focus_skills: number;
  github_configured: boolean;
};

export type PlanRequest = {
  language: string;
  focus: string[];
  occupation: string | null;
};

export type Proposal = {
  status: "found" | "not_found" | "not_applicable" | "error";
  message: string | null;
  library_name: string | null;
  libraries: {
    library_id: string;
    title: string;
    label: string;
    url: string;
  }[];
};

export type ExportFormat = "pdf" | "csv" | "json";

const step = (number: number) => `/learning-plan/steps/${number}`;

export const planApi = {
  get: () => request<PlanView | null>("/learning-plan"),
  create: (body: PlanRequest, onProgress: (progress: Progress) => void) =>
    streamPaid<PlanView>("/learning-plan", body, onProgress),
  searchResources: (number: number, plan_id: string) =>
    postPaid<Proposal>(`${step(number)}/resources/search`, { plan_id }),
  snippet: (number: number, plan_id: string, library_id: string) =>
    request<{ snippet: string | null; error: string | null }>(
      `${step(number)}/resources/snippet?${new URLSearchParams({ plan_id, library_id })}`,
    ),
  addResource: (
    number: number,
    plan_id: string,
    library_id: string,
    title: string,
  ) =>
    postJson<PlanView>(`${step(number)}/resources`, {
      plan_id,
      library_id,
      title,
    }),
  createIssue: (number: number, plan_id: string, title: string, body: string) =>
    postJson<PlanView>(
      `${step(number)}/issue`,
      { plan_id, title, body },
      "POST",
      aiStore.simulationHeaders(),
    ),

  // The file is fetched first, so an error shows on the page instead of replacing it
  async download(format: ExportFormat) {
    let response: Response;
    try {
      response = await fetch(`${API_URL}/learning-plan/export/${format}`, {
        credentials: "include",
      });
    } catch {
      throw new ApiError(0, "Cannot reach the server. Is the API running?");
    }
    if (!response.ok) {
      throw new ApiError(response.status, await errorMessage(response));
    }
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = `nextrole-plan-${new Date().toISOString().slice(0, 10)}.${format}`;
    link.click();
    URL.revokeObjectURL(url);
  },
};
