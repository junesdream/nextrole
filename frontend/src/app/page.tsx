"use client";

import { useAuth } from "@/components/auth-provider";
import { Dashboard } from "@/components/dashboard";
import { StartPage } from "@/components/start/start-page";

export default function HomePage() {
  const { user } = useAuth();

  if (user === undefined) {
    return <p className="text-muted-foreground">Loading…</p>;
  }
  if (user === null) return <StartPage mode="login" />;
  return <Dashboard key={user.id} user={user} />;
}
