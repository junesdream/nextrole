// Types and calls of the chat endpoints
import { aiStore } from "@/lib/ai";
import {
  API_URL,
  ApiError,
  errorMessage,
  postJson,
  request,
  streamPaid,
} from "@/lib/api";
import type { GitHubIssue } from "@/lib/plan-api";
import type { Progress } from "@/lib/progress";

export type ToolCall = {
  name: string;
  args: Record<string, unknown>;
  result: unknown;
  summary: string;
  display: "json" | "error" | "text";
};

export type ChatSource = {
  ad_id: number | null;
  source: string;
  url: string | null;
  title: string | null;
  esco_label: string | null;
  score: number;
  score_label: string;
  snippet: string;
  shortened: boolean;
  text: string;
};

export type IssueProposal = {
  id: string;
  skill: string;
  title: string;
  body: string;
  issue: GitHubIssue | null;
  cancelled: boolean;
};

export type ChatMessage = {
  role: "user" | "assistant";
  content: string;
  tool_calls: ToolCall[];
  sources: ChatSource[];
  usage: { input_tokens: number; output_tokens: number; cost: number } | null;
  preferences: Record<string, string>;
  fallback_models: string[];
  issue_proposals: IssueProposal[];
  saved_preferences: string[];
};

export type ChatView = {
  target_role: string;
  ready: boolean;
  messages: ChatMessage[];
  github_configured: boolean;
  saved_language: string | null;
};

export type JobAdFile = { file_name: string; text: string };

export const chatApi = {
  get: () => request<ChatView>("/chat"),
  send: (
    message: string,
    language: string,
    job_ad: JobAdFile | null,
    onProgress: (progress: Progress) => void,
  ) => streamPaid<ChatView>("/chat", { message, language, job_ad }, onProgress),
  clear: () => request<void>("/chat", { method: "DELETE" }),
  readPdf: (file: File) =>
    request<{ text: string }>("/chat/pdf", {
      method: "POST",
      headers: { "Content-Type": "application/pdf" },
      body: file,
    }),
  createIssue: (id: string, title: string, body: string) =>
    postJson<ChatView>(`/chat/issues/${id}`, { title, body }, "POST", aiStore.simulationHeaders()),
  cancelIssue: (id: string) =>
    request<ChatView>(`/chat/issues/${id}`, { method: "DELETE" }),

  // The file is fetched first, so an error shows on the page instead of replacing it
  async download(format: "json" | "md") {
    let response: Response;
    try {
      response = await fetch(`${API_URL}/chat/export/${format}`, {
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
    link.download = `nextrole-chat-${new Date().toISOString().slice(0, 10)}.${format}`;
    link.click();
    URL.revokeObjectURL(url);
  },
};
