"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { api, ApiError, type Usage, type User } from "@/lib/api";

function message(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong.";
}

export default function HomePage() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [usage, setUsage] = useState<Usage | null>(null);
  const [error, setError] = useState("");

  // Runs again each time the page is shown, so the login is always re-checked
  useEffect(() => {
    let active = true;

    async function load() {
      try {
        const me = await api.me();
        if (!active) return;
        setUser(me);
        const today = await api.usage();
        if (active) setUsage(today);
      } catch (e) {
        if (!active) return;
        if (e instanceof ApiError && e.status === 401) router.replace("/login");
        else setError(message(e));
      }
    }

    load();
    return () => {
      active = false;
      // Do not show this user's data to the next one who logs in
      setUser(null);
      setUsage(null);
      setError("");
    };
  }, [router]);

  async function handleLogout() {
    setError("");
    try {
      await api.logout();
      // A full page load drops all client state of this user
      window.location.assign("/login");
    } catch (e) {
      setError(message(e));
    }
  }

  return (
    <main className="mx-auto w-full max-w-xl px-6 py-16">
      <header className="flex items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">NextRole</h1>
        {user && (
          <button
            type="button"
            onClick={handleLogout}
            className="rounded-md border border-zinc-300 px-3 py-1.5 text-sm dark:border-zinc-700"
          >
            Log out
          </button>
        )}
      </header>

      {error && (
        <p role="alert" className="mt-6 text-sm text-red-600 dark:text-red-400">
          {error}
        </p>
      )}
      {!user && !error && <p className="mt-6 text-zinc-500">Loading…</p>}

      {user && (
        <p className="mt-6">
          Logged in as <strong>{user.username}</strong>
        </p>
      )}
      {usage && (
        <section className="mt-6 rounded-lg border border-zinc-200 p-4 dark:border-zinc-800">
          <h2 className="font-medium">Today&apos;s usage</h2>
          <dl className="mt-3 grid grid-cols-2 gap-y-1 text-sm">
            <dt className="text-zinc-500">Used</dt>
            <dd className="text-right">USD {usage.cost_usd.toFixed(4)}</dd>
            <dt className="text-zinc-500">Daily budget</dt>
            <dd className="text-right">USD {usage.budget_usd.toFixed(2)}</dd>
            <dt className="text-zinc-500">Remaining</dt>
            <dd className="text-right">USD {usage.remaining_usd.toFixed(4)}</dd>
          </dl>
          <p className="mt-3 text-xs text-zinc-500">Resets at 00:00 UTC.</p>
        </section>
      )}
    </main>
  );
}
