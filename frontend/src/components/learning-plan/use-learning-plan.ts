// State and API calls of the learning plan page
import { useCallback, useEffect, useRef, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { api, ApiError, type Profile } from "@/lib/api";
import { useLanguage } from "@/lib/language";
import { planApi, type PlanView } from "@/lib/plan-api";
import { NO_PROGRESS } from "@/lib/progress";

export function useLearningPlan() {
  const { refresh } = useAuth();
  const language = useLanguage();
  // undefined while loading
  const [profile, setProfile] = useState<Profile>();
  const [view, setView] = useState<PlanView | null>(null);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState(NO_PROGRESS);
  const [error, setError] = useState("");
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

  // Runs each time the page is shown; leaving it clears the personal data
  useEffect(() => {
    const started = visit.current;
    Promise.all([api.profile(), planApi.get()]).then(
      ([loaded, plan]) => {
        if (started !== visit.current) return;
        setProfile(loaded);
        setView(plan);
      },
      (e: unknown) => {
        if (started === visit.current) fail(e);
      },
    );
    return () => {
      visit.current += 1;
      setProfile(undefined);
      setView(null);
      setBusy(false);
      setError("");
    };
  }, [fail]);

  // focus = [] is the full plan
  async function create(focus: string[] = [], occupation: string | null = null) {
    const started = visit.current;
    setBusy(true);
    setError("");
    setProgress(NO_PROGRESS);
    try {
      const next = await planApi.create({ language, focus, occupation }, (live) => {
        if (started === visit.current) setProgress(live);
      });
      if (started === visit.current) setView(next);
    } catch (e) {
      if (started === visit.current) fail(e);
    } finally {
      if (started === visit.current) setBusy(false);
    }
  }

  // The profile or the language changed since the shown plan was made
  const stale =
    !!view &&
    (view.profile_changed || (!!view.result && view.language !== language));

  return { profile, view, setView, busy, progress, error, stale, create };
}
