import { ExportButtons } from "@/components/learning-plan/export-buttons";
import { FocusPicker } from "@/components/learning-plan/focus-picker";
import { PlanStepCard } from "@/components/learning-plan/plan-step";
import { RunSteps } from "@/components/learning-plan/run-steps";
import { RoleGap } from "@/components/skill-gap/role-gap";
import { Sources } from "@/components/skill-gap/sources";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { PlanResult, PlanView } from "@/lib/plan-api";

type Props = {
  view: PlanView;
  result: PlanResult;
  busy: boolean;
  stale: boolean;
  onPlan: (focus?: string[], occupation?: string | null) => void;
  onChange: (view: PlanView) => void;
};

export function PlanResults(props: Props) {
  const { view, result, busy, stale, onPlan, onChange } = props;
  const focused = result.focus.length > 0;

  return (
    <>
      <Card>
        <CardHeader>
          <CardTitle>
            <h2>Target role: {view.target_role}</h2>
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <RoleGap
            result={result}
            renderMissing={(gap) => (
              <FocusPicker
                // One selection per shown occupation
                key={gap.occupation}
                missing={gap.missing}
                evidence={gap.evidence}
                max={view.max_focus_skills}
                disabled={busy || stale}
                onUpdate={(skills) => onPlan(skills, gap.occupation)}
              />
            )}
          />
          <details>
            <summary className="cursor-pointer text-primary">
              Analysis steps
            </summary>
            <div className="mt-2">
              <RunSteps view={view} />
            </div>
          </details>
        </CardContent>
      </Card>

      <section className="space-y-3">
        <h2 className="text-xl font-semibold">Learning plan</h2>
        <p className="text-sm text-muted-foreground">
          Plan for: {result.plan_occupation}
          {result.plan_occupation === result.occupation
            ? " (matched occupation)"
            : " (selected in the chart)"}
        </p>
        {focused && (
          <>
            <p className="text-sm text-muted-foreground">
              Focused on {result.planned_skills.length} selected skills:{" "}
              {result.planned_skills.join(", ")}
            </p>
            {result.left_out.length > 0 && (
              <p className="text-sm text-destructive">
                The plan has no step for these selected skills:{" "}
                {result.left_out.join(", ")}
              </p>
            )}
            <Button
              variant="outline"
              disabled={busy || stale}
              onClick={() => onPlan()}
            >
              Reset to full plan
            </Button>
          </>
        )}
        <p>{result.summary}</p>
        {result.coverage_note && (
          <p className="text-sm text-muted-foreground">
            {result.coverage_note}
          </p>
        )}
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b">
                <th className="py-1 pr-2 font-medium">Skill</th>
                <th className="py-1 pr-2 font-medium">Weeks</th>
                <th className="py-1 font-medium">Evidence</th>
              </tr>
            </thead>
            <tbody>
              {result.steps.map((step, index) => (
                <tr key={index} className="border-b">
                  <td className="py-1 pr-2">{step.skill}</td>
                  <td className="py-1 pr-2 tabular-nums">
                    {step.duration_weeks}
                  </td>
                  <td className="py-1">{step.evidence}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!view.github_configured && (
          <p className="text-sm text-muted-foreground">
            GitHub issues are off on this server.
          </p>
        )}
        <ol className="space-y-3">
          {result.steps.map((step, index) => (
            <PlanStepCard
              // A new plan starts with closed panels
              key={`${result.plan_id}-${index}`}
              number={index + 1}
              step={step}
              planId={result.plan_id}
              github={view.github_configured}
              onChange={onChange}
            />
          ))}
        </ol>
        <ExportButtons />
        <Sources sources={result.sources} scoreLabel={result.score_label} />
      </section>
    </>
  );
}
