"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useLayoutEffect, useState, type SubmitEvent } from "react";

import { useAuth } from "@/components/auth-provider";
import { PasswordField, TextField } from "@/components/start/field";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { api } from "@/lib/api";
import { DEMO } from "@/lib/demo";
import { setGuest } from "@/lib/guest";

export type AuthMode = "login" | "register";

export function AuthCard({ mode }: { mode: AuthMode }) {
  const { signIn, error: sessionError } = useAuth();
  const isRegister = mode === "register";
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const router = useRouter();

  function continueAsGuest() {
    setGuest(true);
    router.push("/profile");
  }

  // Next.js keeps a left page alive (hidden), so clear the passwords on leave
  useLayoutEffect(() => {
    return () => {
      setPassword("");
      setRepeat("");
      setError("");
      setPending(false);
    };
  }, []);

  async function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isRegister && password !== repeat) {
      setError("The passwords do not match.");
      return;
    }
    setError("");
    setPending(true);
    try {
      const submit = isRegister ? api.register : api.login;
      signIn(await submit(username, password));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong.");
      setPending(false);
    }
  }

  if (DEMO) {
    return (
      <div className="w-full max-w-sm">
        <Button size="lg" onClick={continueAsGuest} className="w-full">
          Continue as guest
        </Button>
        <p className="mt-2 text-xs text-muted-foreground">Online demo with example data</p>
      </div>
    );
  }

  const title = isRegister ? "Register" : "Log in";

  return (
    <Card className="soft-card w-full max-w-sm text-left">
      <CardHeader>
        <CardTitle>
          <h2>{title}</h2>
        </CardTitle>
        <CardDescription>
          {isRegister ? "Create an account" : "Log in to your account"}
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={handleSubmit} className="space-y-4">
          <TextField
            label="Username"
            value={username}
            onChange={setUsername}
            autoComplete="username"
          />
          <PasswordField
            label="Password"
            value={password}
            onChange={setPassword}
            autoComplete={isRegister ? "new-password" : "current-password"}
          />
          {isRegister && (
            <PasswordField
              label="Repeat password"
              value={repeat}
              onChange={setRepeat}
              autoComplete="new-password"
            />
          )}
          {(error || sessionError) && (
            <p role="alert" className="text-sm text-destructive">
              {error || sessionError}
            </p>
          )}
          <Button type="submit" size="lg" disabled={pending} className="w-full">
            {pending ? "Please wait…" : title}
          </Button>
        </form>
        <Link
          href={isRegister ? "/login" : "/login?mode=register"}
          className="mt-4 inline-block text-sm text-primary underline underline-offset-4"
        >
          {isRegister
            ? "Already have an account? Log in"
            : "No account yet? Register"}
        </Link>
        <Button variant="outline" size="lg" onClick={continueAsGuest} className="mt-4 w-full">
          Continue as guest
        </Button>
        <p className="mt-1 text-xs text-muted-foreground">
          Look around with invented example data. No account needed.
        </p>
      </CardContent>
    </Card>
  );
}
