"use client";

import { useState, type ReactNode } from "react";

import { MissingList } from "@/components/skill-gap/evidence";
import {
  CoveredList,
  MatchList,
  SkillList,
} from "@/components/skill-gap/skill-list";
import { VotesChart } from "@/components/skill-gap/votes-chart";
import { Button } from "@/components/ui/button";
import type { OccupationGap, SkillGap } from "@/lib/api";

function Metrics({ gap }: { gap: OccupationGap }) {
  const metrics = [
    ["Occupation match", `${Math.round(gap.match_score * 100)}%`],
    ["Skills you have", gap.have.length],
    ["Missing (required)", gap.missing.length],
    ["Missing (nice to have)", gap.optional_missing.length],
  ];
  return (
    <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4">
      {metrics.map(([label, value]) => (
        <div
          key={label}
          className="flex flex-col justify-between rounded-lg bg-muted p-2"
        >
          <dt className="text-xs text-muted-foreground">{label}</dt>
          <dd className="text-2xl font-semibold">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

// The gap against the matched occupation, or against one picked in the chart
export function RoleGap({
  result,
  renderMissing,
}: {
  result: Pick<
    SkillGap,
    keyof OccupationGap | "votes" | "comparisons" | "covered"
  >;
  // Replaces the list of missing skills (learning plan: with checkboxes)
  renderMissing?: (gap: OccupationGap) => ReactNode;
}) {
  const [picked, setPicked] = useState("");
  const compared = result.comparisons.find((c) => c.occupation === picked);
  const gap = compared ?? result;

  return (
    <>
      <p>
        Matched occupation: <strong>{result.occupation}</strong>. Based on{" "}
        {result.ad_count} job ads.
      </p>
      {result.match_score < 0.5 && (
        <p className="text-destructive">
          The occupation match is uncertain. Try a more specific target role.
        </p>
      )}
      <VotesChart
        votes={result.votes}
        selected={gap.occupation}
        available={[
          result.occupation,
          ...result.comparisons.map((c) => c.occupation),
        ]}
        onSelect={setPicked}
      />
      {compared && (
        <div className="space-y-2">
          <h3 className="font-medium">
            Compared with: {compared.occupation} (selected)
          </h3>
          <p className="text-xs text-muted-foreground">
            Based on {compared.ad_count} job ads for this occupation. Skills
            counted as covered for the matched occupation still count.
          </p>
          <Button variant="outline" onClick={() => setPicked("")}>
            Back to matched occupation
          </Button>
        </div>
      )}
      <Metrics gap={gap} />
      <p className="text-xs text-muted-foreground">{gap.match_hits}.</p>
      <SkillList title="You have" skills={gap.have} />
      <MatchList matches={gap.matches} />
      {renderMissing ? (
        renderMissing(gap)
      ) : (
        <MissingList skills={gap.missing} evidence={gap.evidence} />
      )}
      <SkillList
        title="Missing (nice to have)"
        skills={gap.optional_missing}
      />
      <CoveredList covered={result.covered} />
    </>
  );
}
