// Typed client for the FastAPI backend. The session is an HttpOnly cookie,
// so every request is sent with credentials: "include".
import { aiStore } from "@/lib/ai";
import { applyEvent, NO_PROGRESS, type Progress } from "@/lib/progress";
import { readEvents } from "@/lib/sse";

export const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export type User = { id: number; username: string };

export type Usage = {
  cost_usd: number;
  budget_usd: number;
  remaining_usd: number;
};

export type Profile = {
  target_role: string;
  cv_text: string; // empty unless the CV is stored in the account
  skills: string[];
};

export type ProfileUpdate = Profile & {
  remember_role: boolean;
  remember_cv: boolean;
};

export type JobSource = {
  ad_id: number | null;
  esco_label: string | null;
  score: number | null; // null for ads cited as evidence
  snippet: string;
};

// One job ad that mentions a skill
export type AdEvidence = {
  ad_id: number;
  quote: string;
  method: "keyword" | "verified"; // skill named in the ad, or other words checked by the AI
};

// "unchecked": only the search by name ran, and no ad names the skill
export type SkillEvidence = {
  skill: string;
  status: "found" | "none" | "unchecked";
  ads: AdEvidence[];
};

export type JobAdComparison = {
  title: string | null;
  have: string[];
  missing_required: string[];
  missing_nice_to_have: string[];
  coverage: CoveredSkill[];
  matches: MatchedSkill[];
};

export type CoveredSkill = {
  required_skill: string;
  covered_by: string;
  reason: string;
};

// Which of the user's skills matched a required skill by name
export type MatchedSkill = {
  required_skill: string;
  user_skill: string;
  method: "exact" | "similar";
  similarity: number;
};

export type OccupationGap = {
  occupation: string;
  match_score: number;
  match_hits: string;
  ad_count: number;
  have: string[];
  missing: string[];
  optional_missing: string[];
  // Those in optional_missing that job ads name, most ads first
  optional_mentioned: { skill: string; ad_count: number }[];
  matches: MatchedSkill[];
  evidence: SkillEvidence[]; // job ads per missing skill
};

// The gap against the matched occupation, plus everything around it
export type SkillGap = OccupationGap & {
  target_role: string;
  votes: Record<string, number>; // occupation -> search hits
  comparisons: OccupationGap[];
  step_durations: Record<string, number>; // step -> seconds
  covered: CoveredSkill[];
  sources: JobSource[];
  score_label: string;
  job_ad: JobAdComparison | null;
  job_ad_error: string | null;
};

export class ApiError extends Error {
  // status 0 means that the server could not be reached
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

type ValidationError = { loc: (string | number)[]; msg: string };

const FALLBACK_MESSAGES: Record<number, string> = {
  400: "The request was not valid.",
  401: "Not logged in.",
  422: "Please check your input.",
  429: "Too many requests. Please wait a moment.",
};

// FastAPI sends "detail" as a string, or as a list of errors for 422
export async function errorMessage(response: Response): Promise<string> {
  const body = await response.json().catch(() => null);
  const detail: unknown = body?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    return (detail as ValidationError[])
      .map((error) => `${error.loc.at(-1)}: ${error.msg}`)
      .join(". ");
  }
  return (
    FALLBACK_MESSAGES[response.status] ??
    `Server error (${response.status}). Please try again.`
  );
}

async function send(path: string, init: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...init,
      credentials: "include",
    });
  } catch {
    throw new ApiError(0, "Cannot reach the server. Is the API running?");
  }
  if (!response.ok) {
    throw new ApiError(response.status, await errorMessage(response));
  }
  return response;
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await send(path, init);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export function postJson<T>(
  path: string,
  body: unknown,
  method = "POST",
  headers: Record<string, string> = {},
): Promise<T> {
  return request<T>(path, {
    method,
    headers: { ...headers, "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

const usageListeners = new Set<() => void>();

// Called after every paid request, also a failed one: it may have cost something
export function onUsageChange(listener: () => void) {
  usageListeners.add(listener);
  return () => {
    usageListeners.delete(listener);
  };
}

const usageChanged = () => usageListeners.forEach((listener) => listener());

// A request that costs money: with the chosen model and the own API key, if set.
// Only these requests carry the key.
export async function postPaid<T>(path: string, body?: unknown): Promise<T> {
  const headers = aiStore.headers();
  const init: RequestInit =
    body === undefined
      ? { method: "POST", headers }
      : {
          method: "POST",
          headers: { ...headers, "Content-Type": "application/json" },
          body: JSON.stringify(body),
        };
  return request<T>(path, init).finally(usageChanged);
}

const LOST = "The connection was lost. Reload the page to see if the request finished.";

// postPaid with live progress: the server sends events while it works, the result comes last
export function streamPaid<T>(
  path: string,
  body: unknown,
  onProgress: (progress: Progress) => void,
): Promise<T> {
  return readStream<T>(path, body, onProgress).finally(usageChanged);
}

async function readStream<T>(
  path: string,
  body: unknown,
  onProgress: (progress: Progress) => void,
): Promise<T> {
  const headers: Record<string, string> = { ...aiStore.headers(), Accept: "text/event-stream" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const response = await send(path, {
    method: "POST",
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  let progress = NO_PROGRESS;
  try {
    for await (const { event, data } of readEvents(response.body!)) {
      if (event === "result") return data as T;
      if (event === "error") {
        const { status, detail } = data as { status: number; detail: string };
        throw new ApiError(status, detail);
      }
      progress = applyEvent(progress, event, data);
      onProgress(progress);
    }
  } catch (e) {
    if (e instanceof ApiError) throw e;
    throw new ApiError(0, LOST);
  }
  throw new ApiError(0, LOST); // the stream ended without a result
}

export type Models = {
  models: { id: string; label: string }[];
  default: string;
};

export type SessionUsage = {
  calls: number;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
};

// Only exists with NEXTROLE_DEV=1 on the server (404 otherwise)
export type Simulator = {
  kinds: string[];
  tool_kinds: string[];
  tools: string[];
  timeout_s: number;
  fallback_model: string;
};

export const api = {
  models: () => request<Models>("/models"),
  sessionUsage: () => request<SessionUsage>("/usage/session"),
  simulator: () => request<Simulator>("/simulator"),
  register: (username: string, password: string) =>
    postJson<User>("/auth/register", { username, password }),
  login: (username: string, password: string) =>
    postJson<User>("/auth/login", { username, password }),
  logout: () => request<void>("/auth/logout", { method: "POST" }),
  me: () => request<User>("/auth/me"),
  usage: () => request<Usage>("/usage"),
  profile: () => request<Profile>("/profile"),
  saveProfile: (update: ProfileUpdate) =>
    postJson<Profile>("/profile", update, "PUT"),
  readCvPdf: (file: File) =>
    request<{ cv_text: string }>("/profile/pdf", {
      method: "POST",
      headers: { "Content-Type": "application/pdf" },
      body: file,
    }),
  extractSkills: (cv_text: string) =>
    postPaid<{ skills: string[] }>("/profile/extract", { cv_text }),
  skillGap: (job_ad: string, onProgress: (progress: Progress) => void) =>
    streamPaid<SkillGap>("/skill-gap", { job_ad }, onProgress),
};
