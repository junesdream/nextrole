import { RoleGap } from "@/components/skill-gap/role-gap";
import {
  CoveredList,
  MatchList,
  SkillList,
} from "@/components/skill-gap/skill-list";
import { Sources } from "@/components/skill-gap/sources";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { SkillGap } from "@/lib/api";

export function Results({ result }: { result: SkillGap }) {
  const ad = result.job_ad;
  return (
    <>
      {result.job_ad_error && (
        <p role="alert" className="text-sm text-destructive">
          {result.job_ad_error}
        </p>
      )}
      {ad && (
        <Card>
          <CardHeader>
            <CardTitle>
              <h2>Your job ad{ad.title ? `: ${ad.title}` : ""}</h2>
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <SkillList title="You have" skills={ad.have} />
            <MatchList matches={ad.matches} />
            <SkillList title="Missing (required)" skills={ad.missing_required} />
            <SkillList
              title="Missing (nice to have)"
              skills={ad.missing_nice_to_have}
            />
            <CoveredList covered={ad.coverage} />
            <p className="text-xs text-muted-foreground">
              Source: the job ad you pasted.
            </p>
          </CardContent>
        </Card>
      )}
      <Card>
        <CardHeader>
          <CardTitle>
            <h2>Target role: {result.target_role}</h2>
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <RoleGap result={result} />
          <details>
            <summary className="cursor-pointer text-primary">
              Analysis steps
            </summary>
            <ul className="mt-2">
              {Object.entries(result.step_durations).map(([step, seconds]) => (
                <li key={step}>
                  ✅ {step} – {seconds.toFixed(1)} s
                </li>
              ))}
            </ul>
          </details>
          <Sources
            sources={result.sources}
            scoreLabel={result.score_label}
          />
        </CardContent>
      </Card>
    </>
  );
}
