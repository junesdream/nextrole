"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { useAuth } from "@/components/auth-provider";
import { ProfileForm } from "@/components/profile/profile-form";

export default function ProfilePage() {
  const router = useRouter();
  const { user } = useAuth();

  useEffect(() => {
    if (user === null) router.replace("/login");
  }, [user, router]);

  if (!user) return <p className="text-muted-foreground">Loading…</p>;
  return <ProfileForm key={user.id} />;
}
