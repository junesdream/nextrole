"use client";

import { SlidersHorizontalIcon } from "lucide-react";
import { useEffect, useId, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { FailureSimulator } from "@/components/layout/failure-simulator";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { aiStore, useApiKey, useModel } from "@/lib/ai";
import { api, type Models } from "@/lib/api";

// Model and own OpenRouter key, as in the Streamlit sidebar. Only with a login:
// every paid action needs one.
export function AiSettings() {
  const { user } = useAuth();
  const [open, setOpen] = useState(false);

  if (!user) return null;

  return (
    <div onKeyDown={(e) => e.key === "Escape" && setOpen(false)}>
      <Button
        variant="ghost"
        size="icon"
        aria-label="AI settings"
        aria-expanded={open}
        title="AI settings"
        onClick={() => setOpen(!open)}
      >
        <SlidersHorizontalIcon />
      </Button>
      {open && <Panel />}
    </div>
  );
}

function Panel() {
  const id = useId();
  const model = useModel();
  const apiKey = useApiKey();
  const [options, setOptions] = useState<Models | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    api.models().then(
      (loaded) => {
        if (!active) return;
        setOptions(loaded);
        // A model the server no longer offers would make every request fail
        const stored = aiStore.model();
        if (stored && !loaded.models.some((m) => m.id === stored)) aiStore.setModel("");
      },
      (e: unknown) => {
        if (active) setError(e instanceof Error ? e.message : "Something went wrong.");
      },
    );
    return () => {
      active = false;
    };
  }, []);

  return (
    // Placed against the header row, so it also fits on a narrow screen
    <div className="absolute top-full right-4 z-50 w-72 space-y-3 rounded-lg border bg-popover p-3 text-sm text-popover-foreground shadow-md">
      <div className="space-y-1.5">
        <Label htmlFor={`${id}-model`}>Model</Label>
        <select
          id={`${id}-model`}
          className="h-8 w-full rounded-lg border bg-background px-2"
          value={model || options?.default || ""}
          disabled={!options}
          onChange={(e) =>
            aiStore.setModel(e.target.value === options?.default ? "" : e.target.value)
          }
        >
          {options?.models.map((m) => (
            <option key={m.id} value={m.id}>
              {m.label}
            </option>
          ))}
        </select>
      </div>

      <div className="space-y-1.5">
        <Label htmlFor={`${id}-key`}>Your OpenRouter API key (optional)</Label>
        <Input
          id={`${id}-key`}
          type="password"
          autoComplete="off"
          spellCheck={false}
          value={apiKey}
          onChange={(e) => aiStore.setApiKey(e.target.value)}
        />
        {apiKey && !aiStore.validKey(apiKey) && (
          <p role="alert" className="text-destructive">
            This does not look like an API key.
          </p>
        )}
        {apiKey && (
          <Button variant="outline" onClick={() => aiStore.setApiKey("")}>
            Remove key
          </Button>
        )}
        <p className="text-muted-foreground">
          Kept only in this browser tab until you log out, and sent only with
          requests that use AI. Without a key, the server&apos;s key is used.
          Scheduled live updates always use the server&apos;s key.
        </p>
      </div>

      <FailureSimulator />

      {error && (
        <p role="alert" className="text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}
