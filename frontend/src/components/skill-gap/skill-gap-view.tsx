"use client";

import Link from "next/link";
import { useId } from "react";

import { LiveProgress } from "@/components/progress/live-progress";
import { Results } from "@/components/skill-gap/results";
import { useSkillGap } from "@/components/skill-gap/use-skill-gap";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { analysisLabel, analysisLine } from "@/lib/progress";

const MAX_AD_CHARS = 10000; // checked by the API (config.MAX_AD_CHARS)

export function SkillGapView() {
  const { profile, jobAd, setJobAd, result, busy, progress, error, analyze } =
    useSkillGap();
  const id = useId();
  const hasProfile = !!profile?.target_role && profile.skills.length > 0;
  const tooLong = jobAd.length > MAX_AD_CHARS;

  return (
    <div className="w-full max-w-xl space-y-6">
      <div>
        <Link href="/" className="text-sm text-primary hover:underline">
          ← Back to overview
        </Link>
        <h1 className="mt-2 text-2xl font-semibold">Skill gap</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Your saved skills compared with your target role. Skills and job ad
          are sent to the LLM (via OpenRouter) for this.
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
        <div className="space-y-3">
          <div className="space-y-1.5">
            <Label htmlFor={id}>Compare with a job ad (optional)</Label>
            <textarea
              id={id}
              rows={6}
              value={jobAd}
              disabled={busy}
              onChange={(e) => setJobAd(e.target.value)}
              className="w-full rounded-lg border border-input bg-transparent px-2.5 py-2 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50"
            />
            <p
              className={`text-xs ${tooLong ? "text-destructive" : "text-muted-foreground"}`}
            >
              {jobAd.length} / {MAX_AD_CHARS} characters
            </p>
          </div>
          <Button size="lg" disabled={busy || tooLong} onClick={analyze}>
            {busy ? "Analyzing…" : "Analyze my skill gap"}
          </Button>
        </div>
      )}
      {busy && (
        <LiveProgress progress={progress} label={analysisLabel(progress)} line={analysisLine} />
      )}
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
      {result && <Results result={result} />}
    </div>
  );
}
