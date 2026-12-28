"use client";

import { usePathname } from "next/navigation";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";

import { aiStore } from "@/lib/ai";
import { api, ApiError, type User } from "@/lib/api";
import { DEMO } from "@/lib/demo";
import { setGuest } from "@/lib/guest";
import { languageStore } from "@/lib/language";
import { syncLanguage } from "@/lib/language-rules";
import { memoryApi } from "@/lib/memory-api";

type Auth = {
  // undefined while the session is being checked, null when logged out
  user: User | null | undefined;
  error: string;
  signIn: (user: User) => void;
  refresh: () => Promise<void>;
};

const AuthContext = createContext<Auth | null>(null);

// One login state for the header and the pages
export function AuthProvider({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const [user, setUser] = useState<User | null | undefined>(
    DEMO ? null : undefined, // the demo has no sessions
  );
  const [error, setError] = useState("");
  // Only the newest answer counts, so an old check cannot undo a login
  const latest = useRef(0);

  const signIn = useCallback((next: User) => {
    latest.current += 1;
    setGuest(false); // a login ends guest mode
    aiStore.claim(next.id); // nothing from another user's session
    setUser(next);
    setError("");
  }, []);

  const applyUser = useCallback((id: number, me: User) => {
    if (id !== latest.current) return;
    setGuest(false);
    aiStore.claim(me.id);
    setUser(me);
    setError("");
  }, []);

  const applyFailure = useCallback((id: number, e: unknown) => {
    if (id !== latest.current) return;
    if (e instanceof ApiError && e.status === 401) {
      aiStore.clear(); // logged out, also by an expired session or in another tab
      setUser(null);
      setError("");
    } else {
      setUser((current) => current ?? null);
      setError(e instanceof Error ? e.message : "Something went wrong.");
    }
  }, []);

  const refresh = useCallback(() => {
    if (DEMO) return Promise.resolve();
    const id = ++latest.current;
    return api.me().then(
      (me) => applyUser(id, me),
      (e: unknown) => applyFailure(id, e),
    );
  }, [applyUser, applyFailure]);

  // Check the session again on every page change
  useEffect(() => {
    if (DEMO) return;
    const id = ++latest.current;
    api.me().then(
      (me) => applyUser(id, me),
      (e: unknown) => applyFailure(id, e),
    );
  }, [pathname, applyUser, applyFailure]);

  // The language follows the login. An unreachable server is not a logout.
  const userId = user === undefined || (!user && error) ? undefined : (user?.id ?? null);
  useEffect(() => {
    if (userId === undefined) return;
    let current = true;
    syncLanguage(
      userId,
      languageStore,
      () => memoryApi.list().then((memory) => memory.items),
      () => current,
    ).catch(() => {
      // The language stays English; the next page load tries again
    });
    return () => {
      current = false;
    };
  }, [userId]);

  return (
    <AuthContext value={{ user, error, signIn, refresh }}>
      {children}
    </AuthContext>
  );
}

export function useAuth(): Auth {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error("useAuth needs an AuthProvider");
  return auth;
}
