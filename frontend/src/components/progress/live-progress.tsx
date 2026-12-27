import type { Progress, Step } from "@/lib/progress";

type Props = {
  progress: Progress;
  label: string;
  line?: (step: Step) => string; // text of a step in the list
};

// What Streamlit shows with st.status and st.progress while a request runs
export function LiveProgress({ progress, label, line }: Props) {
  return (
    <div className="space-y-2 rounded-xl bg-card p-3 text-sm ring-1 ring-foreground/10">
      <p aria-live="polite" className="font-medium">
        {label}
      </p>
      {progress.fraction !== null && (
        <progress
          value={progress.fraction}
          max={1}
          aria-label="Update progress"
          className="w-full accent-primary"
        />
      )}
      {line && progress.steps.length > 0 && (
        <ul className="text-muted-foreground">
          {progress.steps.map((step) => (
            <li key={step.id}>{line(step)}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
