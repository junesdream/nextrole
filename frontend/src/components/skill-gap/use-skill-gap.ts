// State and API calls of the skill gap page
import { useCallback, useEffect, useRef, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { api, ApiError, type Profile, type SkillGap } from "@/lib/api";
import { NO_PROGRESS } from "@/lib/progress";

export function useSkillGap() {
  const { refresh } = useAuth();
  // null while loading
  const [profile, setProfile] = useState<Profile | null>(null);
  const [jobAd, setJobAd] = useState("");
  const [result, setResult] = useState<SkillGap | null>(null);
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
    api.profile().then(
      (loaded) => {
        if (started === visit.current) setProfile(loaded);
      },
      (e: unknown) => {
        if (started === visit.current) fail(e);
      },
    );
    return () => {
      visit.current += 1;
      setProfile(null);
      setJobAd("");
      setResult(null);
      setBusy(false);
      setError("");
    };
  }, [fail]);

  async function analyze() {
    const started = visit.current;
    setBusy(true);
    setError("");
    setResult(null);
    setProgress(NO_PROGRESS);
    try {
      const next = await api.skillGap(jobAd, (live) => {
        if (started === visit.current) setProgress(live);
      });
      if (started === visit.current) setResult(next);
    } catch (e) {
      if (started === visit.current) fail(e);
    } finally {
      if (started === visit.current) setBusy(false);
    }
  }

  return { profile, jobAd, setJobAd, result, busy, progress, error, analyze };
}
