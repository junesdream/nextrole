"use client";

import { useEffect, useId, useState } from "react";

import { useAction } from "@/components/learning-plan/use-action";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { planApi, type PlanView, type Proposal } from "@/lib/plan-api";

type Props = {
  number: number;
  planId: string;
  proposal: Proposal;
  onAdded: (view: PlanView) => void;
};

export function LibraryChoice({ number, planId, proposal, onAdded }: Props) {
  const id = useId();
  const [chosen, setChosen] = useState(proposal.libraries[0]);
  const [title, setTitle] = useState(`${chosen.title} docs`);
  // Docs excerpt per library id; only the chosen one is loaded
  const [docs, setDocs] = useState<Record<string, string>>({});
  const { busy, error, run } = useAction();
  const libraryId = chosen.library_id;
  const excerpt = docs[libraryId];

  useEffect(() => {
    if (excerpt !== undefined) return;
    let active = true;
    const store = (text: string) => {
      if (active) setDocs((current) => ({ ...current, [libraryId]: text }));
    };
    planApi.snippet(number, planId, libraryId).then(
      ({ snippet, error }) => store(error ?? snippet ?? ""),
      () => store("Could not load the docs excerpt."),
    );
    return () => {
      active = false;
    };
  }, [number, planId, libraryId, excerpt]);

  const add = () =>
    run(async () => {
      onAdded(await planApi.addResource(number, planId, libraryId, title));
    });

  return (
    <fieldset className="space-y-2 rounded-lg border p-3">
      <legend className="px-1">
        Context7 libraries for <strong>{proposal.library_name}</strong>
      </legend>
      {proposal.libraries.map((library) => (
        <label key={library.library_id} className="flex items-center gap-2">
          <input
            type="radio"
            name={id}
            className="accent-primary"
            checked={library.library_id === libraryId}
            onChange={() => {
              setChosen(library);
              setTitle(`${library.title} docs`);
            }}
          />
          {library.label}
        </label>
      ))}
      <a
        href={chosen.url}
        target="_blank"
        rel="noreferrer"
        className="block text-primary underline"
      >
        Open {chosen.title} on Context7
      </a>
      <p className="whitespace-pre-wrap text-muted-foreground">
        {excerpt ?? "Loading docs…"}
      </p>
      <Label htmlFor={`${id}-title`}>Link text</Label>
      <Input
        id={`${id}-title`}
        value={title}
        maxLength={200}
        onChange={(e) => setTitle(e.target.value)}
      />
      <Button disabled={busy} onClick={add}>
        {busy ? "Adding…" : "Add to plan"}
      </Button>
      {error && (
        <p role="alert" className="text-destructive">
          {error}
        </p>
      )}
    </fieldset>
  );
}
