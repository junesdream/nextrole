import Link from "next/link";
import { useId, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { Overview, SearchRequest } from "@/lib/knowledge-api";
import { LANGUAGES } from "@/lib/languages";

const SELECT =
  "h-8 w-full rounded-lg border border-input bg-background px-2 text-sm disabled:opacity-50";

type Props = {
  overview: Overview;
  loggedIn: boolean;
  busy: boolean;
  onSearch: (body: SearchRequest) => void;
};

export function SearchForm({ overview, loggedIn, busy, onSearch }: Props) {
  const collections = Object.keys(overview.counts);
  const [question, setQuestion] = useState("");
  const [compare, setCompare] = useState(false);
  const [hybrid, setHybrid] = useState(overview.hybrid_default);
  const [collection, setCollection] = useState(collections[0]);
  const [occupation, setOccupation] = useState("");
  const [k, setK] = useState(4);
  const id = useId();
  // Only job ads have an occupation per document
  const filterable = compare || overview.job_collections.includes(collection);

  function submit(e: FormEvent) {
    e.preventDefault();
    onSearch({
      question,
      collection,
      compare,
      hybrid,
      occupation: filterable && occupation ? occupation : null,
      k,
    });
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      <div className="space-y-1.5">
        <Label htmlFor={`${id}-q`}>Question</Label>
        <Input
          id={`${id}-q`}
          value={question}
          placeholder="e.g. Welche Skills brauche ich als Webentwickler?"
          onChange={(e) => setQuestion(e.target.value)}
        />
        <p className="text-xs text-muted-foreground">
          Any supported language: {LANGUAGES.map((l) => l.label).join(", ")}
        </p>
      </div>
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          className="accent-primary"
          checked={compare}
          onChange={(e) => setCompare(e.target.checked)}
        />
        Compare chunking A/B (full ads and chunks side by side)
      </label>
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          className="accent-primary"
          checked={hybrid}
          onChange={(e) => setHybrid(e.target.checked)}
        />
        Hybrid search (BM25 + vector, merged with Reciprocal Rank Fusion)
      </label>
      <div className="grid gap-3 sm:grid-cols-3">
        <label className="space-y-1.5">
          <span className="font-medium">Collection</span>
          <select
            className={SELECT}
            value={collection}
            disabled={compare}
            onChange={(e) => setCollection(e.target.value)}
          >
            {collections.map((name) => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </label>
        <label className="space-y-1.5">
          <span className="font-medium">Occupation filter</span>
          <select
            className={SELECT}
            value={occupation}
            disabled={!filterable}
            onChange={(e) => setOccupation(e.target.value)}
          >
            <option value="">All</option>
            {overview.occupations.map((o) => (
              <option key={o.occupation}>{o.occupation}</option>
            ))}
          </select>
        </label>
        <label className="space-y-1.5">
          <span className="font-medium">Results (k): {k}</span>
          <input
            type="range"
            min={3}
            max={10}
            value={k}
            className="w-full accent-primary"
            onChange={(e) => setK(Number(e.target.value))}
          />
        </label>
      </div>
      <Button type="submit" size="lg" disabled={busy || !loggedIn}>
        {busy ? "Searching…" : "Search"}
      </Button>
      {!loggedIn && (
        <p className="text-muted-foreground">
          <Link href="/login" className="text-primary underline">
            Log in
          </Link>{" "}
          to search. A search calls the LLM and counts toward your limits.
        </p>
      )}
    </form>
  );
}
