import { Details } from "@/components/chat/details";
import { ChatIssue } from "@/components/chat/issue-proposal";
import { Markdown } from "@/components/chat/markdown";
import { Button } from "@/components/ui/button";
import type { ChatMessage, ChatView } from "@/lib/chat-api";

// Same format as job_ad_message in the backend
const JOB_AD = /^([\s\S]*?)\n\nJob ad \(from ([^\n]*)\):\n([\s\S]*)$/;

export function UserMessage({ content }: { content: string }) {
  const match = JOB_AD.exec(content);
  return (
    <div className="ml-8 rounded-xl bg-muted p-3">
      <p className="sr-only">You</p>
      <p className="whitespace-pre-wrap break-words">{match ? match[1] : content}</p>
      {match && (
        <details className="mt-2">
          <summary className="cursor-pointer text-primary">Job ad ({match[2]})</summary>
          <p className="whitespace-pre-wrap break-words">{match[3]}</p>
        </details>
      )}
    </div>
  );
}

type Props = {
  message: ChatMessage;
  configured: boolean;
  onChange: (view: ChatView) => void;
  onRetry: (() => void) | null; // newest answer only
  busy: boolean;
};

export function AssistantMessage({ message, configured, onChange, onRetry, busy }: Props) {
  const failed = message.tool_calls
    .map((call) => call.result as { status?: string; tool: string; reason: string } | null)
    .filter((result) => result?.status === "error");
  const preferences = Object.entries(message.preferences);
  const usage = message.usage;

  return (
    <div className="space-y-2 rounded-xl bg-card p-3 ring-1 ring-foreground/10">
      <p className="sr-only">NextRole</p>
      <Markdown text={message.content} />
      {usage && (
        <p className="text-xs text-muted-foreground">
          {(usage.input_tokens + usage.output_tokens).toLocaleString("en-US")} tokens · $
          {usage.cost.toFixed(4)}
        </p>
      )}
      <p className="text-xs text-muted-foreground">
        {preferences.length > 0
          ? `Applied preferences: ${preferences.map(([k, v]) => `${k} = ${v}`).join(", ")}`
          : "No saved preferences"}
      </p>
      {message.fallback_models.length > 0 && (
        <p className="text-xs text-muted-foreground">
          Answered with fallback model {message.fallback_models.join(", ")}
        </p>
      )}
      {failed.map((error, i) => (
        <p key={i} className="text-destructive">
          ⚠️ Incomplete: {error!.tool} failed ({error!.reason})
        </p>
      ))}
      {failed.length > 0 && onRetry && (
        <Button variant="outline" disabled={busy} onClick={onRetry}>
          Retry
        </Button>
      )}
      {message.saved_preferences.length > 0 && (
        <p className="text-xs text-muted-foreground">
          Saved to your memory: {message.saved_preferences.join(", ")}
          {message.saved_preferences.includes("language") &&
            ". The new language applies from your next message."}
        </p>
      )}
      {message.issue_proposals.map((proposal) => (
        <ChatIssue key={proposal.id} proposal={proposal} configured={configured} onChange={onChange} />
      ))}
      <Details calls={message.tool_calls} sources={message.sources} />
    </div>
  );
}
