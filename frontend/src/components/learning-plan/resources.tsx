"use client";

import { useState } from "react";

import { LibraryChoice } from "@/components/learning-plan/library-choice";
import { useAction } from "@/components/learning-plan/use-action";
import { Button } from "@/components/ui/button";
import { planApi, type PlanView, type Proposal } from "@/lib/plan-api";

type Props = {
  number: number;
  resources: { title: string; url: string }[];
  planId: string;
  onChange: (view: PlanView) => void;
};

// Accepted resources of a step, plus Context7: search -> choose -> "Add to plan"
export function StepResources({ number, resources, planId, onChange }: Props) {
  const [proposal, setProposal] = useState<Proposal | null>(null);
  const { busy, error, run } = useAction();

  const search = () =>
    run(async () => {
      setProposal(null);
      setProposal(await planApi.searchResources(number, planId));
    });

  return (
    <div className="space-y-2">
      {resources.length > 0 && (
        <p>
          <strong>Resources:</strong>{" "}
          {resources.map((resource, index) => (
            <span key={resource.url}>
              {index > 0 && " · "}
              <a
                href={resource.url}
                target="_blank"
                rel="noreferrer"
                className="text-primary underline"
              >
                {resource.title}
              </a>
            </span>
          ))}
        </p>
      )}
      <Button variant="outline" disabled={busy} onClick={search}>
        {busy ? "Searching Context7…" : "Find learning resources (Context7)"}
      </Button>
      {error && (
        <p role="alert" className="text-destructive">
          {error}
        </p>
      )}
      {proposal && proposal.status !== "found" && (
        <p role="status" className="text-muted-foreground">
          {proposal.message} The plan is unchanged.
        </p>
      )}
      {proposal?.status === "found" && (
        <LibraryChoice
          number={number}
          planId={planId}
          proposal={proposal}
          onAdded={(view) => {
            setProposal(null);
            onChange(view);
          }}
        />
      )}
    </div>
  );
}
