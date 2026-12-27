import { ExternalLink } from "@/components/chat/markdown";
import type { ChatSource, ToolCall } from "@/lib/chat-api";

const BLOCK = "max-h-64 overflow-auto whitespace-pre-wrap break-words rounded-lg bg-muted p-2 text-xs";

function Result({ call }: { call: ToolCall }) {
  const text =
    typeof call.result === "string" ? call.result : JSON.stringify(call.result, null, 2);
  if (call.display === "error") return <p className="text-destructive">{text}</p>;
  return (
    <details>
      <summary className="cursor-pointer text-muted-foreground">Result</summary>
      <pre className={BLOCK}>{text}</pre>
    </details>
  );
}

// Tool calls and sources below an answer
export function Details({ calls, sources }: { calls: ToolCall[]; sources: ChatSource[] }) {
  if (calls.length === 0) return null;
  return (
    <div className="space-y-2">
      <details>
        <summary className="cursor-pointer text-primary">Tool calls ({calls.length})</summary>
        <ol className="mt-2 space-y-3">
          {calls.map((call, i) => (
            <li key={i} className="space-y-1">
              <p className="font-medium">
                {i + 1}. {call.name}
              </p>
              <p>{call.summary}</p>
              <details>
                <summary className="cursor-pointer text-muted-foreground">Args</summary>
                <pre className={BLOCK}>{JSON.stringify(call.args, null, 2)}</pre>
              </details>
              <Result call={call} />
            </li>
          ))}
        </ol>
      </details>
      {sources.length > 0 && (
        <details>
          <summary className="cursor-pointer text-primary">Sources ({sources.length})</summary>
          <ul className="mt-2 space-y-3">
            {sources.map((source, i) => (
              <li key={i}>
                <p className="font-medium">
                  {source.source} ·{" "}
                  {source.source === "Arbeitnow" ? (
                    <ExternalLink href={source.url ?? ""}>{source.title}</ExternalLink>
                  ) : (
                    `Ad ${source.ad_id}`
                  )}
                  {source.esco_label && ` · ${source.esco_label}`} · {source.score_label}{" "}
                  {source.score.toFixed(3)}
                </p>
                <p className="text-muted-foreground">{source.snippet}</p>
                {source.shortened && (
                  <details>
                    <summary className="cursor-pointer text-muted-foreground">Show full text</summary>
                    <p className="whitespace-pre-wrap text-muted-foreground">{source.text}</p>
                  </details>
                )}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
