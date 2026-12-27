"use client";

import { useId, useState, type FormEvent } from "react";

import { useAction } from "@/components/learning-plan/use-action";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { chatApi, type ChatView, type IssueProposal } from "@/lib/chat-api";

type Props = {
  proposal: IssueProposal;
  configured: boolean;
  onChange: (view: ChatView) => void;
};

// Issue drafted by the agent: preview (editable) -> confirm -> issue link
export function ChatIssue({ proposal, configured, onChange }: Props) {
  const id = useId();
  const [title, setTitle] = useState(proposal.title);
  const [body, setBody] = useState(proposal.body);
  const { busy, error, run } = useAction();

  if (proposal.issue) {
    return (
      <div className="space-y-2">
        <p role="status">
          {proposal.issue.created ? "GitHub issue created" : "Already exists"}: #
          {proposal.issue.number} {proposal.issue.title}
        </p>
        <a
          href={proposal.issue.url}
          target="_blank"
          rel="noreferrer"
          className={buttonVariants({ variant: "outline" })}
        >
          Open issue
        </a>
      </div>
    );
  }
  if (proposal.cancelled) {
    return <p className="text-muted-foreground">GitHub issue for {proposal.skill} cancelled.</p>;
  }

  function confirm(event: FormEvent) {
    event.preventDefault();
    run(async () => onChange(await chatApi.createIssue(proposal.id, title, body)));
  }

  return (
    <form onSubmit={confirm} className="space-y-2 rounded-lg border p-3">
      <p>
        <strong>GitHub issue preview</strong> (nothing is sent before you confirm)
      </p>
      <Label htmlFor={`${id}-title`}>Title</Label>
      <Input id={`${id}-title`} value={title} maxLength={256} onChange={(e) => setTitle(e.target.value)} />
      <Label htmlFor={`${id}-body`}>Body (Markdown)</Label>
      <textarea
        id={`${id}-body`}
        rows={10}
        value={body}
        onChange={(e) => setBody(e.target.value)}
        className="w-full rounded-lg border border-input bg-transparent px-2.5 py-2 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
      />
      <div className="flex gap-2">
        <Button type="submit" disabled={busy || !configured}>
          {busy ? "Working…" : "Confirm & create"}
        </Button>
        <Button
          type="button"
          variant="outline"
          disabled={busy}
          onClick={() => run(async () => onChange(await chatApi.cancelIssue(proposal.id)))}
        >
          Cancel
        </Button>
      </div>
      {!configured && <p className="text-muted-foreground">GitHub issues are off on this server.</p>}
      {error && (
        <p role="alert" className="text-destructive">
          {error}
        </p>
      )}
    </form>
  );
}
