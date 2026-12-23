import type { PlanView } from "@/lib/plan-api";

const ICONS = { done: "✅", failed: "⚠️", "not run": "⏸️" };

// ✅ done / ⚠️ failed / ⏸️ not run, for the analysis steps and the plan
export function RunSteps({ view }: { view: PlanView }) {
  return (
    <ul className="text-sm">
      {view.run_steps.map((step) => (
        <li key={step.name}>
          {ICONS[step.status]} {step.name}
          {step.seconds !== null && ` – ${step.seconds.toFixed(1)} s`}
          {step.status !== "done" && ` – ${step.status}`}
        </li>
      ))}
    </ul>
  );
}
