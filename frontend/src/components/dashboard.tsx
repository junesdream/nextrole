"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { StepCards } from "@/components/step-cards";
import { UsageCard } from "@/components/usage-card";
import { api, ApiError, type Usage, type User } from "@/lib/api";

export function Dashboard({ user }: { user: User }) {
  const { refresh } = useAuth();
  const [usage, setUsage] = useState<Usage | null>(null);
  const [error, setError] = useState("");

  // Runs again each time the page is shown, so the numbers are current
  useEffect(() => {
    let active = true;

    async function load() {
      try {
        const today = await api.usage();
        if (active) setUsage(today);
      } catch (e) {
        if (!active) return;
        // The session has ended: the provider then shows the start page
        if (e instanceof ApiError && e.status === 401) refresh();
        else setError(e instanceof Error ? e.message : "Something went wrong.");
      }
    }

    load();
    return () => {
      active = false;
      setUsage(null);
      setError("");
    };
  }, [refresh]);

  return (
    <div className="w-full max-w-xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Your next role</h1>
        <p className="mt-1 text-muted-foreground">
          Logged in as <strong>{user.username}</strong>
        </p>
      </div>
      <StepCards />
      <Link href="/chat" className="soft-card block rounded-xl bg-card p-4">
        <p className="font-medium">Chat</p>
        <p className="mt-1 text-sm text-muted-foreground">
          Ask the career coach about your profile or a job ad.
        </p>
      </Link>
      <Link href="/memory" className="soft-card block rounded-xl bg-card p-4">
        <p className="font-medium">My memory</p>
        <p className="mt-1 text-sm text-muted-foreground">
          See, edit and delete what NextRole remembers about you.
        </p>
      </Link>
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
      {!usage && !error && <p className="text-muted-foreground">Loading…</p>}
      {usage && <UsageCard usage={usage} />}
    </div>
  );
}
