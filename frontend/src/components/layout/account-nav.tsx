"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { Button, buttonVariants } from "@/components/ui/button";
import { aiStore } from "@/lib/ai";
import { api } from "@/lib/api";
import { DEMO } from "@/lib/demo";
import { setGuest, useGuest } from "@/lib/guest";

export function AccountNav() {
  const { user, refresh } = useAuth();
  const guest = useGuest();
  const router = useRouter();
  const [error, setError] = useState("");

  async function handleLogout() {
    setError("");
    aiStore.clear(); // first, so the key is gone even if the logout request fails
    try {
      await api.logout();
      // Re-check the session so the header and pages see the logout
      await refresh();
      router.push("/");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong.");
    }
  }

  if (user === undefined) return null;

  if (user === null) {
    return (
      <div className="flex items-center gap-1">
        {guest && (
          <Button
            variant="outline"
            onClick={() => {
              router.push("/");
              setGuest(false);
            }}
          >
            Exit guest
          </Button>
        )}
        {!DEMO && (
          <>
            <Link
              href="/login"
              className={buttonVariants({
                variant: "ghost",
                className: "text-primary hover:text-primary",
              })}
            >
              Log in
            </Link>
            <Link href="/login?mode=register" className={buttonVariants()}>
              Register
            </Link>
          </>
        )}
      </div>
    );
  }

  return (
    <div className="flex min-w-0 items-center gap-2">
      {error && (
        <span role="alert" title={error} className="text-xs text-destructive">
          Logout failed
        </span>
      )}
      <span className="max-w-24 truncate text-sm font-medium sm:max-w-48">
        {user.username}
      </span>
      <Button variant="outline" onClick={handleLogout}>
        Log out
      </Button>
    </div>
  );
}
