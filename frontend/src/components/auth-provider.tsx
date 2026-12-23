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

import { api, ApiError, type User } from "@/lib/api";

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
  const [user, setUser] = useState<User | null | undefined>(undefined);
  const [error, setError] = useState("");
  // Only the newest answer counts, so an old check cannot undo a login
  const latest = useRef(0);

  const signIn = useCallback((next: User) => {
    latest.current += 1;
    setUser(next);
    setError("");
  }, []);

  const applyUser = useCallback((id: number, me: User) => {
    if (id !== latest.current) return;
    setUser(me);
    setError("");
  }, []);

  const applyFailure = useCallback((id: number, e: unknown) => {
    if (id !== latest.current) return;
    if (e instanceof ApiError && e.status === 401) {
      setUser(null);
      setError("");
    } else {
      setUser((current) => current ?? null);
      setError(e instanceof Error ? e.message : "Something went wrong.");
    }
  }, []);

  const refresh = useCallback(() => {
    const id = ++latest.current;
    return api.me().then(
      (me) => applyUser(id, me),
      (e: unknown) => applyFailure(id, e),
    );
  }, [applyUser, applyFailure]);

  // Check the session again on every page change
  useEffect(() => {
    const id = ++latest.current;
    api.me().then(
      (me) => applyUser(id, me),
      (e: unknown) => applyFailure(id, e),
    );
  }, [pathname, applyUser, applyFailure]);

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
