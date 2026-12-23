"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect } from "react";

import { useAuth } from "@/components/auth-provider";
import { StartPage } from "@/components/start/start-page";

const LOADING = <p className="text-muted-foreground">Loading…</p>;

function Login() {
  const router = useRouter();
  const { user } = useAuth();
  const mode = useSearchParams().get("mode") === "register" ? "register" : "login";

  // A logged-in user belongs on the dashboard
  useEffect(() => {
    if (user) router.replace("/");
  }, [user, router]);

  return user === null ? <StartPage mode={mode} /> : LOADING;
}

// useSearchParams needs a Suspense boundary for prerendering
export default function LoginPage() {
  return (
    <Suspense fallback={LOADING}>
      <Login />
    </Suspense>
  );
}
