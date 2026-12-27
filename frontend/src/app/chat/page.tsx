"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { useAuth } from "@/components/auth-provider";
import { ChatPageView } from "@/components/chat/chat-view";

export default function ChatPage() {
  const router = useRouter();
  const { user } = useAuth();

  useEffect(() => {
    if (user === null) router.replace("/login");
  }, [user, router]);

  if (!user) return <p className="text-muted-foreground">Loading…</p>;
  return <ChatPageView key={user.id} />;
}
