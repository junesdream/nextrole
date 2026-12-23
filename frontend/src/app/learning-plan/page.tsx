"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { useAuth } from "@/components/auth-provider";
import { LearningPlanView } from "@/components/learning-plan/plan-view";

export default function LearningPlanPage() {
  const router = useRouter();
  const { user } = useAuth();

  useEffect(() => {
    if (user === null) router.replace("/login");
  }, [user, router]);

  if (!user) return <p className="text-muted-foreground">Loading…</p>;
  return <LearningPlanView key={user.id} />;
}
