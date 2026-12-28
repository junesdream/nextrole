import { GitHubStepIssue } from "@/components/learning-plan/github-issue";
import { StepResources } from "@/components/learning-plan/resources";
import { AdQuotes } from "@/components/skill-gap/evidence";
import type { PlanStep, PlanView } from "@/lib/plan-api";

type Props = {
  number: number;
  step: PlanStep;
  planId: string;
  github: boolean;
  onChange: (view: PlanView) => void;
};

export function PlanStepCard({ number, step, planId, github, onChange }: Props) {
  const unit = step.duration_weeks === 1 ? "week" : "weeks";
  return (
    <li className="space-y-2 rounded-xl bg-card p-4 text-sm ring-1 ring-foreground/10">
      <h3 className="text-base font-medium">
        {number}. {step.skill} · {step.duration_weeks} {unit}
      </h3>
      <p>
        <strong>Why:</strong> {step.why}
      </p>
      <p>
        <strong>Action:</strong> {step.action}
      </p>
      {step.deliverables.length > 0 && (
        <div>
          <strong>Deliverables:</strong>
          <ul className="list-disc pl-5">
            {step.deliverables.map((item, index) => (
              <li key={index}>{item}</li>
            ))}
          </ul>
        </div>
      )}
      <div className="text-xs">
        <p className="text-muted-foreground">Evidence: {step.evidence}</p>
        <AdQuotes ads={step.ads} />
      </div>
      <StepResources
        number={number}
        resources={step.resources}
        planId={planId}
        onChange={onChange}
      />
      {step.same_issue_as ? (
        <p className="text-xs text-muted-foreground">
          Same skill as step {step.same_issue_as}: its GitHub issue covers this
          step too.
        </p>
      ) : (
        <GitHubStepIssue
          number={number}
          step={step}
          planId={planId}
          configured={github}
          onChange={onChange}
        />
      )}
    </li>
  );
}
