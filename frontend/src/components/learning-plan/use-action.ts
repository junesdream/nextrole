// Loading and error state of one API action
import { useCallback, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { ApiError } from "@/lib/api";

export function useAction() {
  const { refresh } = useAuth();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const run = useCallback(
    async (call: () => Promise<void>) => {
      setBusy(true);
      setError("");
      try {
        await call();
      } catch (e) {
        // The session has ended: the page then redirects to the login
        if (e instanceof ApiError && e.status === 401) refresh();
        else setError(e instanceof Error ? e.message : "Something went wrong.");
      } finally {
        setBusy(false);
      }
    },
    [refresh],
  );

  return { busy, error, run };
}
