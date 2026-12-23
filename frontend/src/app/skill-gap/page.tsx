"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { useAuth } from "@/components/auth-provider";
import { SkillGapView } from "@/components/skill-gap/skill-gap-view";

export default function SkillGapPage() {
  const router = useRouter();
  const { user } = useAuth();

  useEffect(() => {
    if (user === null) router.replace("/login");
  }, [user, router]);

  if (!user) return <p className="text-muted-foreground">Loading…</p>;
  return <SkillGapView key={user.id} />;
}
