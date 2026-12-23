"use client";

import { useId, useState, type FormEvent } from "react";

import { useAction } from "@/components/learning-plan/use-action";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { planApi, type PlanStep, type PlanView } from "@/lib/plan-api";

type Props = {
  number: number;
  step: PlanStep;
  planId: string;
  configured: boolean;
  onChange: (view: PlanView) => void;
};

// Preview (editable) -> confirm -> issue link. The server never creates it twice.
export function GitHubStepIssue(props: Props) {
  const { number, step, planId, configured, onChange } = props;
  const id = useId();
  const [open, setOpen] = useState(false);
  const [title, setTitle] = useState(step.issue_title);
  const [body, setBody] = useState(step.issue_body);
  const { busy, error, run } = useAction();

  if (step.issue) {
    return (
      <div className="space-y-2">
        <p role="status">
          {step.issue.created ? "GitHub issue created" : "Already exists"}: #
          {step.issue.number} {step.issue.title}
        </p>
        <a
          href={step.issue.url}
          target="_blank"
          rel="noreferrer"
          className={buttonVariants({ variant: "outline" })}
        >
          Open issue
        </a>
      </div>
    );
  }

  if (!open) {
    return (
      <Button
        variant="outline"
        disabled={!configured}
        onClick={() => setOpen(true)}
      >
        Create GitHub issue
      </Button>
    );
  }

  function confirm(event: FormEvent) {
    event.preventDefault();
    run(async () => {
      onChange(await planApi.createIssue(number, planId, title, body));
    });
  }

  return (
    <form onSubmit={confirm} className="space-y-2 rounded-lg border p-3">
      <p>
        <strong>Preview</strong> (nothing is sent before you confirm)
      </p>
      <Label htmlFor={`${id}-title`}>Title</Label>
      <Input
        id={`${id}-title`}
        value={title}
        maxLength={256}
        onChange={(e) => setTitle(e.target.value)}
      />
      <Label htmlFor={`${id}-body`}>Body (Markdown)</Label>
      <textarea
        id={`${id}-body`}
        rows={12}
        value={body}
        onChange={(e) => setBody(e.target.value)}
        className="w-full rounded-lg border border-input bg-transparent px-2.5 py-2 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
      />
      <div className="flex gap-2">
        <Button type="submit" disabled={busy}>
          {busy ? "Creating…" : "Confirm & create"}
        </Button>
        <Button variant="outline" disabled={busy} onClick={() => setOpen(false)}>
          Cancel
        </Button>
      </div>
      {error && (
        <p role="alert" className="text-destructive">
          {error}
        </p>
      )}
    </form>
  );
}
