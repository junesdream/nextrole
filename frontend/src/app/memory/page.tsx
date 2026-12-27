"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { useAuth } from "@/components/auth-provider";
import { MemoryView } from "@/components/memory/memory-view";

export default function MemoryPage() {
  const router = useRouter();
  const { user } = useAuth();

  useEffect(() => {
    if (user === null) router.replace("/login");
  }, [user, router]);

  if (!user) return <p className="text-muted-foreground">Loading…</p>;
  // The key drops all state when another user logs in
  return <MemoryView key={user.id} />;
}
