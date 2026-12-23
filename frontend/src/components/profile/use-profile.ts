// State and API calls of the profile page
import { useCallback, useEffect, useRef, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { api, ApiError, type ProfileUpdate } from "@/lib/api";

export type Busy = "loading" | "pdf" | "extract" | "save" | null;

const EMPTY: ProfileUpdate = {
  target_role: "",
  cv_text: "",
  skills: [],
  remember_role: true,
  remember_cv: false,
};

export function useProfile() {
  const { refresh } = useAuth();
  const [form, setForm] = useState<ProfileUpdate>(EMPTY);
  const [loaded, setLoaded] = useState(false);
  const [busy, setBusy] = useState<Busy>("loading");
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  // Raised when the page is left, so late answers are dropped
  const visit = useRef(0);

  const change = useCallback((values: Partial<ProfileUpdate>) => {
    setForm((current) => ({ ...current, ...values }));
    setSaved(false);
  }, []);

  const fail = useCallback(
    (e: unknown) => {
      // The session has ended: the page then redirects to the login
      if (e instanceof ApiError && e.status === 401) refresh();
      else setError(e instanceof Error ? e.message : "Something went wrong.");
    },
    [refresh],
  );

  const run = useCallback(
    async <T>(kind: Busy, call: () => Promise<T>, done: (result: T) => void) => {
      const started = visit.current;
      setBusy(kind);
      setError("");
      setSaved(false);
      try {
        const result = await call();
        if (started !== visit.current) return false;
        done(result);
        return true;
      } catch (e) {
        if (started === visit.current) fail(e);
        return false;
      } finally {
        if (started === visit.current) setBusy(null);
      }
    },
    [fail],
  );

  // Runs each time the page is shown; leaving it clears the personal data.
  // The state already says "loading", so it is only set once the answer is here.
  useEffect(() => {
    const started = visit.current;
    api.profile().then(
      (profile) => {
        if (started !== visit.current) return;
        setForm({ ...EMPTY, ...profile, remember_cv: profile.cv_text !== "" });
        setLoaded(true);
        setBusy(null);
      },
      (e: unknown) => {
        if (started !== visit.current) return;
        fail(e);
        setBusy(null);
      },
    );
    return () => {
      visit.current += 1;
      setForm(EMPTY);
      setLoaded(false);
      setBusy("loading");
      setError("");
      setSaved(false);
    };
  }, [fail]);

  const readPdf = (file: File) =>
    run("pdf", () => api.readCvPdf(file), ({ cv_text }) => change({ cv_text }));

  const extract = () =>
    run(
      "extract",
      () => api.extractSkills(form.cv_text),
      ({ skills }) => {
        change({ skills });
        if (skills.length === 0) setError("No skills were found in this CV.");
      },
    );

  // The CV stays in the form, also when it is not stored in the account
  const save = () =>
    run(
      "save",
      () => api.saveProfile(form),
      ({ skills }) => {
        change({ skills });
        setSaved(true);
      },
    );

  return { form, change, loaded, busy, error, saved, readPdf, extract, save };
}
