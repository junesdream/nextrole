"use client";

import { useRouter } from "next/navigation";
import { useLayoutEffect, useState, type SubmitEvent } from "react";

import { api } from "@/lib/api";

const INPUT_CLASS =
  "mt-1 w-full rounded-md border border-zinc-300 bg-transparent px-3 py-2 dark:border-zinc-700";

export default function LoginPage() {
  const router = useRouter();
  const [isRegister, setIsRegister] = useState(false);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);

  // Next.js keeps a left page alive (hidden), so clear the passwords on leave
  useLayoutEffect(() => {
    return () => {
      setPassword("");
      setRepeat("");
      setError("");
      setPending(false);
    };
  }, []);

  function switchMode() {
    setIsRegister(!isRegister);
    setRepeat("");
    setError("");
  }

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
      await submit(username, password);
      router.replace("/");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong.");
      setPending(false);
    }
  }

  return (
    <main className="mx-auto w-full max-w-sm px-6 py-16">
      <h1 className="text-2xl font-semibold">NextRole</h1>
      <p className="mt-1 text-zinc-500">
        {isRegister ? "Create an account" : "Log in to your account"}
      </p>

      <form onSubmit={handleSubmit} className="mt-8 space-y-4">
        <label className="block text-sm font-medium">
          Username
          <input
            className={INPUT_CLASS}
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            autoComplete="username"
            required
          />
        </label>
        <label className="block text-sm font-medium">
          Password
          <input
            className={INPUT_CLASS}
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete={isRegister ? "new-password" : "current-password"}
            required
          />
        </label>
        {isRegister && (
          <label className="block text-sm font-medium">
            Repeat password
            <input
              className={INPUT_CLASS}
              type="password"
              value={repeat}
              onChange={(e) => setRepeat(e.target.value)}
              autoComplete="new-password"
              required
            />
          </label>
        )}

        {error && (
          <p role="alert" className="text-sm text-red-600 dark:text-red-400">
            {error}
          </p>
        )}

        <button
          type="submit"
          disabled={pending}
          className="w-full rounded-md bg-foreground px-4 py-2 font-medium text-background disabled:opacity-50"
        >
          {pending ? "Please wait…" : isRegister ? "Register" : "Log in"}
        </button>
      </form>

      <button
        type="button"
        onClick={switchMode}
        disabled={pending}
        className="mt-4 text-sm underline"
      >
        {isRegister
          ? "Already have an account? Log in"
          : "No account yet? Register"}
      </button>
    </main>
  );
}
