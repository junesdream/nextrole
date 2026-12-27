// Result of a run, run history and latest digest. No hooks.
import { formatTime, type RunRecord } from "@/lib/live-api";

const STATUS = { ok: "✅ ok", partial: "⚠️ partial", error: "❌ error" };

export function RunCounts({ record }: { record: RunRecord }) {
  const counts = [
    ["Fetched", record.fetched, `API rows incl. ${record.duplicates} duplicates`],
    ["IT ads", record.it_jobs, "new + updated + unchanged"],
    ["New", record.new, ""],
    ["Updated", record.updated, ""],
    ["Unchanged", record.unchanged, "Same text, not re-embedded"],
  ] as const;

  return (
    <div className="space-y-2">
      <dl className="grid grid-cols-5 gap-2">
        {counts.map(([label, value, title]) => (
          <div key={label} title={title || undefined}>
            <dt className="text-muted-foreground">{label}</dt>
            <dd className="text-2xl font-semibold">{value}</dd>
          </div>
        ))}
      </dl>
      {record.errors.length > 0 ? (
        <div role="alert" className="text-destructive">
          <p>Errors in this run:</p>
          <ul className="list-disc pl-5">
            {record.errors.map((e, i) => (
              <li key={i} className="break-words">
                {e}
              </li>
            ))}
          </ul>
        </div>
      ) : (
        <p role="status">
          Update finished: {record.new} new, {record.updated} updated,{" "}
          {record.unchanged} unchanged live ads.
        </p>
      )}
    </div>
  );
}

function Digest({ record }: { record: RunRecord }) {
  return (
    <div className="space-y-2">
      <p className="text-muted-foreground">
        Run {formatTime(record.time)} · target role &apos;{record.target_role}
        &apos; · new live ads since the previous run that match the role
      </p>
      {record.digest.length === 0 && (
        <p>No new live ads matched the target role in this run.</p>
      )}
      <ul className="list-disc pl-5">
        {record.digest.map((item, i) => (
          <li key={i}>
            {item.url.startsWith("http") ? (
              <a
                href={item.url}
                target="_blank"
                rel="noreferrer"
                className="text-primary underline"
              >
                {item.title}
              </a>
            ) : (
              item.title
            )}{" "}
            · {item.company} · {item.esco_label}
          </li>
        ))}
      </ul>
    </div>
  );
}

const HEADERS = [
  "Time", "Trigger", "Status", "Fetched", "Duplicates", "IT ads",
  "New", "Updated", "Unchanged", "Digest", "Errors",
];

export function RunHistory({ runs }: { runs: RunRecord[] }) {
  if (runs.length === 0) {
    return <p>No runs yet. Click &quot;Update now&quot; or start the worker.</p>;
  }
  const latest = runs.find((r) => r.target_role); // runs are newest first

  return (
    <div className="space-y-6">
      <div className="max-h-80 overflow-auto">
        <table className="w-full text-left whitespace-nowrap">
          <thead>
            <tr className="border-b">
              {HEADERS.map((h) => (
                <th key={h} className="px-2 py-1">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {runs.map((r, i) => (
              <tr key={i} className="border-b tabular-nums">
                {[
                  formatTime(r.time), r.trigger, STATUS[r.status], r.fetched,
                  r.duplicates, r.it_jobs, r.new, r.updated, r.unchanged,
                  r.digest.length, r.errors.join("; "),
                ].map((cell, j) => (
                  <td key={j} className="px-2 py-1">
                    {cell}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="space-y-2">
        <h2 className="text-lg font-semibold">Latest digest</h2>
        {latest ? (
          <Digest record={latest} />
        ) : (
          <p>No digest yet: set a target role in the schedule.</p>
        )}
      </div>
    </div>
  );
}
