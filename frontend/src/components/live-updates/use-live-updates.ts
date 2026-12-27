// State and API calls of the live updates page
import { useCallback, useEffect, useRef, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { api, ApiError } from "@/lib/api";
import {
  liveApi,
  type LiveStatus,
  type RunRecord,
  type Schedule,
} from "@/lib/live-api";
import { NO_PROGRESS, type Progress } from "@/lib/progress";

export function useLiveUpdates() {
  const { user, refresh } = useAuth();
  // null while loading
  const [status, setStatus] = useState<LiveStatus | null>(null);
  // Prefills the digest role of a logged-in user
  const [profileRole, setProfileRole] = useState("");
  const [record, setRecord] = useState<RunRecord | null>(null);
  const [busy, setBusy] = useState(false);
  // Set only while "Update now" runs
  const [progress, setProgress] = useState<Progress | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  // Raised when the page is left, so late answers are dropped
  const visit = useRef(0);
  const userId = user?.id;

  const fail = useCallback(
    (e: unknown) => {
      if (e instanceof ApiError && e.status === 401) refresh();
      setError(e instanceof Error ? e.message : "Something went wrong.");
    },
    [refresh],
  );

  useEffect(() => {
    const started = visit.current;
    liveApi.status().then(
      (loaded) => {
        if (started === visit.current) setStatus(loaded);
      },
      (e: unknown) => {
        if (started === visit.current) fail(e);
      },
    );
    if (userId !== undefined) {
      api.profile().then(
        (profile) => {
          if (started === visit.current) setProfileRole(profile.target_role);
        },
        () => {}, // only a prefill
      );
    }
    return () => {
      visit.current += 1;
      setStatus(null);
      setProfileRole("");
      setRecord(null);
      setBusy(false);
      setProgress(null);
      setError("");
      setNotice("");
    };
  }, [fail, userId]);

  // One request at a time; late answers after leaving the page are dropped
  async function run(action: () => Promise<() => void>) {
    const started = visit.current;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const apply = await action();
      if (started === visit.current) apply();
    } catch (e) {
      if (started === visit.current) fail(e);
    } finally {
      if (started === visit.current) setBusy(false);
    }
  }

  const updateNow = () =>
    run(async () => {
      const started = visit.current;
      const show = (live: Progress | null) => {
        if (started === visit.current) setProgress(live);
      };
      setRecord(null);
      show(NO_PROGRESS);
      try {
        const next = await liveApi.run(show);
        const loaded = await liveApi.status();
        return () => {
          setRecord(next);
          setStatus(loaded);
        };
      } finally {
        show(null);
      }
    });

  const saveSchedule = (schedule: Schedule) =>
    run(async () => {
      const loaded = await liveApi.saveSchedule(schedule);
      return () => {
        setStatus(loaded);
        setNotice(
          schedule.enabled ? "Schedule saved." : "Schedule saved (paused).",
        );
      };
    });

  const cancelSchedule = () =>
    run(async () => {
      const loaded = await liveApi.cancelSchedule();
      return () => {
        setStatus(loaded);
        setNotice("Schedule cancelled.");
      };
    });

  return {
    loggedIn: !!user,
    status,
    profileRole,
    record,
    busy,
    progress,
    error,
    notice,
    updateNow,
    saveSchedule,
    cancelSchedule,
  };
}
