// State and API calls of the chat page
import { useCallback, useEffect, useRef, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { ApiError } from "@/lib/api";
import { chatApi, type ChatView, type JobAdFile } from "@/lib/chat-api";
import { LANGUAGES, setLanguage, useLanguage } from "@/lib/language";
import { NO_PROGRESS } from "@/lib/progress";

export function useChat() {
  const { refresh } = useAuth();
  const language = useLanguage();
  // null while loading
  const [chat, setChat] = useState<ChatView | null>(null);
  // The question that is being answered
  const [pending, setPending] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // Tool calls of the pending question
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
    chatApi.get().then(
      (loaded) => {
        if (started === visit.current) setChat(loaded);
      },
      (e: unknown) => {
        if (started === visit.current) fail(e);
      },
    );
    return () => {
      visit.current += 1;
      setChat(null);
      setPending(null);
      setBusy(false);
      setError("");
    };
  }, [fail]);

  // True if the call worked
  async function run(call: () => Promise<void>): Promise<boolean> {
    const started = visit.current;
    setBusy(true);
    setError("");
    try {
      await call();
      return true;
    } catch (e) {
      if (started === visit.current) fail(e);
      return false;
    } finally {
      if (started === visit.current) {
        setBusy(false);
        setPending(null);
      }
    }
  }

  function send(message: string, jobAd: JobAdFile | null = null) {
    const started = visit.current;
    setPending(jobAd ? `${message}\n\nJob ad: ${jobAd.file_name}`.trim() : message);
    setProgress(NO_PROGRESS);
    return run(async () => {
      const next = await chatApi.send(message, language, jobAd, (live) => {
        if (started === visit.current) setProgress(live);
      });
      if (started !== visit.current) return;
      setChat(next);
      // "Remember that I prefer German" also switches the language menu
      const saved = LANGUAGES.find((l) => l.code === next.saved_language);
      if (saved) setLanguage(saved.code);
    });
  }

  function clear() {
    return run(async () => {
      await chatApi.clear();
      setChat((current) => current && { ...current, messages: [] });
    });
  }

  const download = (format: "json" | "md") => run(() => chatApi.download(format));

  return { chat, setChat, pending, progress, busy, error, send, clear, download };
}
