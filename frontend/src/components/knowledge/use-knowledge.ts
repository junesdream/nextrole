// State and API calls of the knowledge base page
import { useCallback, useEffect, useRef, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { ApiError } from "@/lib/api";
import {
  knowledgeApi,
  type Overview,
  type SearchRequest,
  type SearchResult,
} from "@/lib/knowledge-api";

export function useKnowledge() {
  const { refresh } = useAuth();
  // null while loading
  const [overview, setOverview] = useState<Overview | null>(null);
  const [result, setResult] = useState<SearchResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  // Raised when the page is left, so late answers are dropped
  const visit = useRef(0);

  const fail = useCallback(
    (e: unknown) => {
      if (e instanceof ApiError && e.status === 401) refresh();
      setError(e instanceof Error ? e.message : "Something went wrong.");
    },
    [refresh],
  );

  // Runs each time the page is shown; leaving it clears the question's results
  useEffect(() => {
    const started = visit.current;
    knowledgeApi.overview().then(
      (loaded) => {
        if (started === visit.current) setOverview(loaded);
      },
      (e: unknown) => {
        if (started === visit.current) fail(e);
      },
    );
    return () => {
      visit.current += 1;
      setResult(null);
      setBusy(false);
      setError("");
    };
  }, [fail]);

  async function search(body: SearchRequest) {
    const started = visit.current;
    setBusy(true);
    setError("");
    setResult(null);
    try {
      const next = await knowledgeApi.search(body);
      if (started === visit.current) setResult(next);
    } catch (e) {
      if (started === visit.current) fail(e);
    } finally {
      if (started === visit.current) setBusy(false);
    }
  }

  return { overview, result, busy, error, search };
}
