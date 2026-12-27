"use client";

import { useAuth } from "@/components/auth-provider";
import { SearchForm } from "@/components/knowledge/search-form";
import { SearchResults } from "@/components/knowledge/search-results";
import { useKnowledge } from "@/components/knowledge/use-knowledge";

// Public: guests can see what is stored, the search needs a login
export default function KnowledgeBasePage() {
  const { user } = useAuth();
  const { overview, result, busy, error, search } = useKnowledge();
  const counts = Object.entries(overview?.counts ?? {});
  const empty = counts.length > 0 && counts.every(([, n]) => n === 0);

  return (
    <div className="w-full max-w-3xl space-y-6 text-sm">
      <h1 className="text-2xl font-semibold">Knowledge base</h1>

      <section className="space-y-3">
        <h2 className="text-lg font-semibold">What is in the knowledge base</h2>
        <p>
          <strong>Dataset:</strong>{" "}
          <a
            href="https://huggingface.co/datasets/Crisp-Unimib/JobSet"
            className="text-primary underline"
          >
            Crisp-Unimib/JobSet
          </a>{" "}
          – synthetic English job ads with ESCO skills (CC BY 4.0). NextRole
          uses the IT subset of <strong>1,248 ads</strong>.
        </p>
        <p className="text-muted-foreground">
          Note: the data is synthetic. It is for learning and career orientation
          only, not for automated hiring decisions.
        </p>
        {!overview && !error && (
          <p className="text-muted-foreground">Loading…</p>
        )}
        <dl className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          {counts.map(([name, count]) => (
            <div key={name} className="min-w-0">
              <dt className="break-words text-muted-foreground">{name}</dt>
              <dd className="text-2xl font-semibold">
                {count.toLocaleString("en-US")}
              </dd>
            </div>
          ))}
        </dl>
        {overview?.counts.job_postings_full === 0 && (
          <p className="text-muted-foreground">
            job_postings_full is empty (needed for the A/B comparison). Build it
            with <code>uv run python -m nextrole.pipeline.ingest --only-full</code>.
          </p>
        )}
        {empty && (
          <p className="text-destructive">
            The knowledge base is empty. Build it with{" "}
            <code>uv run python -m nextrole.pipeline.ingest</code>.
          </p>
        )}
        {overview && (
          <details open>
            <summary className="cursor-pointer font-medium">
              Occupations ({overview.occupations.length})
            </summary>
            <div className="mt-2 max-h-72 overflow-auto">
              <table className="w-full text-left">
                <thead>
                  <tr className="border-b">
                    <th className="py-1">Occupation</th>
                    <th className="py-1 text-right">Ads</th>
                  </tr>
                </thead>
                <tbody>
                  {overview.occupations.map((o) => (
                    <tr key={o.occupation} className="border-b">
                      <td className="py-1">{o.occupation}</td>
                      <td className="py-1 text-right tabular-nums">{o.ads}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        )}
      </section>

      <section className="space-y-3">
        <h2 className="text-lg font-semibold">Search the knowledge base</h2>
        {overview && (
          <SearchForm
            overview={overview}
            loggedIn={!!user}
            busy={busy}
            onSearch={search}
          />
        )}
        {error && (
          <p role="alert" className="text-destructive">
            {error}
          </p>
        )}
        {result && <SearchResults result={result} />}
      </section>
    </div>
  );
}
