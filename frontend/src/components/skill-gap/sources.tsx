import type { JobSource } from "@/lib/api";

// The job ads an analysis is based on
export function Sources({
  sources,
  scoreLabel,
}: {
  sources: JobSource[];
  scoreLabel: string;
}) {
  if (sources.length === 0) {
    return null;
  }
  return (
    <details>
      <summary className="cursor-pointer text-primary">
        Sources ({sources.length} job ads)
      </summary>
      <ul className="mt-2 space-y-3">
        {sources.map((source) => (
          <li key={source.ad_id}>
            <p className="font-medium">
              Ad {source.ad_id} · {source.esco_label}
              {source.score !== null &&
                ` · ${scoreLabel} ${source.score.toFixed(3)}`}
            </p>
            <p className="text-muted-foreground">{source.snippet}</p>
          </li>
        ))}
      </ul>
    </details>
  );
}
