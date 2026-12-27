// Live progress of a long request, built from the events of the backend's api/progress.py.
// No imports, so that `node --test` can load this file (tests/progress.test.mjs).

export type Step = {
  id: string;
  name: string;
  state: "running" | "done" | "failed";
  seconds: number | null;
  saved: boolean; // result of an earlier request, not run again
};

export type Progress = {
  steps: Step[];
  fraction: number | null; // live updates only
  text: string;
};

export const NO_PROGRESS: Progress = { steps: [], fraction: null, text: "" };

export function applyEvent(progress: Progress, event: string, data: unknown): Progress {
  if (event === "progress") {
    const { fraction, text } = data as { fraction: number; text: string };
    return { ...progress, fraction, text };
  }
  if (event !== "step") return progress;
  const step = data as Step;
  const known = progress.steps.some((s) => s.id === step.id);
  const steps = known
    ? progress.steps.map((s) => (s.id === step.id ? step : s))
    : [...progress.steps, step];
  return { ...progress, steps };
}

const running = (progress: Progress) =>
  progress.steps.findLast((step) => step.state === "running");

// Same texts as the Streamlit chat page
export function chatLabel(progress: Progress): string {
  const step = running(progress);
  if (step) return `Calling ${step.name} ...`;
  return progress.steps.length > 0 ? "Writing answer..." : "Thinking...";
}

export function chatLine({ name, state }: Step): string {
  if (state === "running") return `Calling ${name} ...`;
  return state === "done" ? `✓ ${name} done` : `✗ ${name} failed`;
}

// Skill gap and learning plan
export function analysisLabel(progress: Progress): string {
  const step = running(progress);
  if (!step) return "Analyzing...";
  return step.name === "create_learning_plan"
    ? "Creating learning plan..."
    : `Running ${step.name}...`;
}

export function analysisLine({ name, state, seconds, saved }: Step): string {
  if (state === "running") return `⏳ ${name}`;
  if (state === "failed") return `⚠️ ${name} failed`;
  const time = seconds === null ? "" : ` – ${seconds.toFixed(1)} s`;
  return `✅ ${name}${time}${saved ? " (saved)" : ""}`;
}
