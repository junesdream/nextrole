"use client";

import Link from "next/link";

import { PlanResults } from "@/components/learning-plan/plan-results";
import { RunSteps } from "@/components/learning-plan/run-steps";
import { useLearningPlan } from "@/components/learning-plan/use-learning-plan";
import { LiveProgress } from "@/components/progress/live-progress";
import { Button } from "@/components/ui/button";
import { analysisLabel, analysisLine } from "@/lib/progress";

export function LearningPlanView() {
  const { profile, view, setView, busy, progress, error, stale, create } =
    useLearningPlan();
  const hasProfile = !!profile?.target_role && profile.skills.length > 0;
  const failure = view?.error;
  const result = view?.result;

  return (
    <div className="w-full max-w-xl space-y-6">
      <div>
        <Link href="/" className="text-sm text-primary hover:underline">
          ← Back to overview
        </Link>
        <h1 className="mt-2 text-2xl font-semibold">Learning plan</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          A plan for the skills your target role asks for. Your skills are sent
          to the LLM (via OpenRouter) for this.
        </p>
      </div>

      {!profile && !error && (
        <p className="text-muted-foreground">Loading…</p>
      )}
      {profile && !hasProfile && (
        <p>
          You need a saved target role and skills first.{" "}
          <Link href="/profile" className="text-primary underline">
            Set up your profile
          </Link>
          .
        </p>
      )}
      {hasProfile && (
        <Button size="lg" disabled={busy} onClick={() => create()}>
          {busy ? "Working…" : "Analyze my profile"}
        </Button>
      )}
      {busy && (
        <LiveProgress progress={progress} label={analysisLabel(progress)} line={analysisLine} />
      )}
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
      {stale && (
        <p className="text-sm text-destructive">
          Your profile or language changed. Click “Analyze my profile” to
          update.
        </p>
      )}

      {view && failure && (
        <div className="space-y-2">
          {!result && <RunSteps view={view} />}
          <p role="alert" className="text-sm text-destructive">
            {failure.message}{" "}
            {result
              ? "The plan below is unchanged."
              : "Finished steps are kept; a retry starts at the failed step."}
          </p>
          {failure.retryable ? (
            <Button
              variant="outline"
              disabled={busy}
              onClick={() => create(failure.focus, failure.occupation)}
            >
              Retry
            </Button>
          ) : (
            <p className="text-sm">
              This fails again with the same input. Please check your profile or
              select other skills.
            </p>
          )}
        </div>
      )}

      {view && result && (
        <PlanResults
          view={view}
          result={result}
          busy={busy}
          stale={stale}
          onPlan={create}
          onChange={setView}
        />
      )}
    </div>
  );
}
