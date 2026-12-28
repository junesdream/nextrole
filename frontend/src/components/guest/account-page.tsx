"use client";

// A page for logged-in users that shows an example to guests
import { useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";

import { useAuth } from "@/components/auth-provider";
import type { User } from "@/lib/api";
import { DEMO } from "@/lib/demo";
import { useGuest } from "@/lib/guest";

type Props = {
  example: ReactNode;
  children: (user: User) => ReactNode;
};

export function AccountPage({ example, children }: Props) {
  const router = useRouter();
  const { user } = useAuth();
  const guest = useGuest();

  useEffect(() => {
    if (user === null && !guest) router.replace(DEMO ? "/" : "/login");
  }, [user, guest, router]);

  if (user) return children(user);
  if (user === null && guest) return example;
  return <p className="text-muted-foreground">Loading…</p>;
}
