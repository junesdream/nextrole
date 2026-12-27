// Typed client for the FastAPI backend. The session is an HttpOnly cookie,
// so every request is sent with credentials: "include".
import { aiStore } from "@/lib/ai";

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
  score: number;
  snippet: string;
};

export type JobAdComparison = {
  title: string | null;
  have: string[];
  missing_required: string[];
  missing_nice_to_have: string[];
  coverage: CoveredSkill[];
};

export type CoveredSkill = {
  required_skill: string;
  covered_by: string;
  reason: string;
};

export type OccupationGap = {
  occupation: string;
  match_score: number;
  match_hits: string;
  ad_count: number;
  have: string[];
  missing: string[];
  optional_missing: string[];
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

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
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
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export function postJson<T>(
  path: string,
  body: unknown,
  method = "POST",
): Promise<T> {
  return request<T>(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

// A request that costs money: with the chosen model and the own API key, if set.
// Only these requests carry the key.
export async function postPaid<T>(path: string, body?: unknown): Promise<T> {
  const headers = aiStore.headers();
  if (body === undefined) return request<T>(path, { method: "POST", headers });
  return request<T>(path, {
    method: "POST",
    headers: { ...headers, "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export type Models = {
  models: { id: string; label: string }[];
  default: string;
};

export const api = {
  models: () => request<Models>("/models"),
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
  skillGap: (job_ad: string) => postPaid<SkillGap>("/skill-gap", { job_ad }),
};
