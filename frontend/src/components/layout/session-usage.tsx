"use client";

import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { api, onUsageChange, type SessionUsage as Totals } from "@/lib/api";

// "Usage this session" of the Streamlit sidebar: LLM calls since this login
export function SessionUsage() {
  const { user } = useAuth();
  const pathname = usePathname();
  const [totals, setTotals] = useState<Totals | null>(null);
  const userId = user?.id;

  useEffect(() => {
    if (userId === undefined) return;
    let active = true;
    // Only the newest answer counts
    let latest = 0;
    const load = () => {
      const id = ++latest;
      api.sessionUsage().then(
        (loaded) => {
          if (active && id === latest) setTotals(loaded);
        },
        () => {}, // only information; an ended session is handled by the pages
      );
    };
    load();
    const stop = onUsageChange(load);
    return () => {
      active = false;
      stop();
    };
  }, [userId, pathname]);

  // Nothing of a previous login is shown
  useEffect(() => () => setTotals(null), [userId]);

  if (userId === undefined || !totals) return null;

  const tokens = totals.input_tokens + totals.output_tokens;
  return (
    <p className="px-4 pt-2 text-center text-xs text-muted-foreground">
      Usage this session: {totals.calls} calls · {tokens.toLocaleString("en-US")} tokens · $
      {totals.cost_usd.toFixed(4)}
    </p>
  );
}
