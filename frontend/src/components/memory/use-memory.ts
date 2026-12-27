// State and API calls of the "My memory" page
import { useCallback, useEffect, useRef, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { ApiError } from "@/lib/api";
import { setLanguage } from "@/lib/language";
import { savedLanguage } from "@/lib/language-rules";
import { memoryApi, type Memory, type MemoryKey } from "@/lib/memory-api";

export function useMemory() {
  const { refresh } = useAuth();
  // null while loading
  const [items, setItems] = useState<Memory[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  // Raised when the page is left, so late answers are dropped
  const visit = useRef(0);

  const fail = useCallback(
    (e: unknown) => {
      // The session has ended: the page then redirects to the login
      if (e instanceof ApiError && e.status === 401) refresh();
      else setError(e instanceof Error ? e.message : "Something went wrong.");
    },
    [refresh],
  );

  const load = useCallback(() => {
    const started = visit.current;
    return memoryApi.list().then(
      (loaded) => {
        if (started === visit.current) setItems(loaded.items);
      },
      (e: unknown) => {
        if (started === visit.current) fail(e);
      },
    );
  }, [fail]);

  // Runs each time the page is shown; leaving it clears the personal data
  useEffect(() => {
    load();
    return () => {
      visit.current += 1;
      setItems(null);
      setBusy(false);
      setError("");
      setNotice("");
    };
  }, [load]);

  // True if the call worked
  async function run(
    call: () => Promise<{ items: Memory[] }>,
    message: (result: { items: Memory[] }) => string,
  ): Promise<boolean> {
    const started = visit.current;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const result = await call();
      if (started !== visit.current) return false;
      setItems(result.items);
      setNotice(message(result));
      return true;
    } catch (e) {
      if (started === visit.current) {
        fail(e);
        // The item is gone already (deleted elsewhere): show the current list
        if (e instanceof ApiError && e.status === 404) await load();
      }
      return false;
    } finally {
      if (started === visit.current) setBusy(false);
    }
  }

  const save = (key: MemoryKey, value: string) =>
    run(
      () => memoryApi.save(key, value),
      (result) => {
        const language = key === "language" && savedLanguage(result.items);
        if (language) setLanguage(language);
        return "Saved.";
      },
    );

  const remove = (id: number) =>
    run(
      () => memoryApi.remove(id),
      () => "Item deleted.",
    );

  const removeAll = () => {
    let count = 0;
    return run(
      async () => {
        const result = await memoryApi.removeAll();
        count = result.deleted;
        return result;
      },
      () =>
        `Deleted ${count} items. Your account still exists; nothing is remembered any more.`,
    );
  };

  const retry = () => {
    setError("");
    load();
  };

  return { items, busy, error, notice, save, remove, removeAll, retry };
}
