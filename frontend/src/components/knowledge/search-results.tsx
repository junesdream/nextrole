import { Card, CardContent } from "@/components/ui/card";
import type { Hit, SearchColumn, SearchResult } from "@/lib/knowledge-api";

function HitCard({ hit }: { hit: Hit }) {
  return (
    <Card size="sm">
      <CardContent className="space-y-1">
        <p className="font-medium">
          {hit.url?.startsWith("http") ? (
            <a
              href={hit.url}
              target="_blank"
              rel="noreferrer"
              className="text-primary underline"
            >
              {hit.label}
            </a>
          ) : (
            hit.label
          )}{" "}
          · score {hit.score.toFixed(3)}
        </p>
        <p className="text-muted-foreground">{hit.preview}</p>
        {hit.full_text && (
          <details>
            <summary className="cursor-pointer">Show full text</summary>
            <p className="mt-1 whitespace-pre-wrap text-muted-foreground">
              {hit.full_text}
            </p>
          </details>
        )}
      </CardContent>
    </Card>
  );
}

function Hits({ column, hybrid }: { column: SearchColumn; hybrid: boolean }) {
  return (
    <div className="space-y-2">
      <p className="text-xs text-muted-foreground">
        Method:{" "}
        {hybrid
          ? "Hybrid (BM25 + vector, RRF) · score = RRF, bigger = better"
          : "Vector · score = distance, smaller = more similar"}
      </p>
      {column.hits.length === 0 && <p>No hits found.</p>}
      {column.hits.map((hit, i) => (
        <HitCard key={i} hit={hit} />
      ))}
    </div>
  );
}

export function SearchResults({ result }: { result: SearchResult }) {
  const [first] = result.columns;

  if (result.columns.length > 1) {
    return (
      <div className="space-y-3">
        <p className="text-muted-foreground">
          Full ads and chunks have different score ranges, so compare the hits,
          not the scores across columns.
        </p>
        <div className="grid gap-4 sm:grid-cols-2">
          {result.columns.map((column) => (
            <section key={column.name} className="min-w-0 space-y-2">
              <h3 className="font-semibold">{column.name}</h3>
              <p>English query: {column.english_query}</p>
              <Hits column={column} hybrid={result.hybrid} />
            </section>
          ))}
        </div>
      </div>
    );
  }

  // The RAG process step by step
  return (
    <div className="space-y-2">
      <p>
        <strong>1. Question:</strong> {result.question}
      </p>
      <p>
        <strong>2. Detected language:</strong> {first.language_name} (
        {first.language})
      </p>
      <p>
        <strong>3. English query:</strong> {first.english_query}
      </p>
      <p>
        <strong>4. Variants:</strong>
      </p>
      <ul className="list-disc pl-5">
        {first.variants.map((variant, i) => (
          <li key={i}>{variant}</li>
        ))}
      </ul>
      <p>
        <strong>5. Hits:</strong> {first.hits.length}
      </p>
      <Hits column={first} hybrid={result.hybrid} />
    </div>
  );
}
