"use client";

import { useEffect, useId, useState } from "react";

import { Label } from "@/components/ui/label";
import { aiStore, useFailure, useFailureTool } from "@/lib/ai";
import { api, type Simulator } from "@/lib/api";

const SELECT = "h-8 w-full rounded-lg border bg-background px-2";

// "Developer: simulate failure" of the Streamlit sidebar. Shown only if the server
// runs with NEXTROLE_DEV=1; the server also ignores the choice without it.
export function FailureSimulator() {
  const id = useId();
  const failure = useFailure();
  const tool = useFailureTool();
  const [options, setOptions] = useState<Simulator | null>(null);

  useEffect(() => {
    let active = true;
    api.simulator().then(
      (loaded) => {
        if (active) setOptions(loaded);
      },
      () => {}, // 404: no dev mode, so nothing is shown
    );
    return () => {
      active = false;
    };
  }, []);

  if (!options) return null;

  const needsTool = options.tool_kinds.includes(failure);
  const choose = (kind: string) => {
    if (kind === "none") aiStore.setFailure("");
    else if (options.tool_kinds.includes(kind)) aiStore.setFailure(kind, tool || options.tools[0]);
    else aiStore.setFailure(kind);
  };

  return (
    <fieldset className="space-y-1.5 border-t pt-3">
      <legend className="font-medium">Developer: simulate failure</legend>
      <Label htmlFor={`${id}-kind`}>Failure</Label>
      <select
        id={`${id}-kind`}
        className={SELECT}
        value={failure || "none"}
        onChange={(e) => choose(e.target.value)}
      >
        {options.kinds.map((kind) => (
          <option key={kind}>{kind}</option>
        ))}
      </select>
      {needsTool && (
        <>
          <Label htmlFor={`${id}-tool`}>Tool</Label>
          <select
            id={`${id}-tool`}
            className={SELECT}
            value={tool}
            onChange={(e) => aiStore.setFailure(failure, e.target.value)}
          >
            {options.tools.map((name) => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </>
      )}
      {failure === "timeout" && (
        <p className="text-muted-foreground">
          The tool hangs; it fails after {options.timeout_s} s.
        </p>
      )}
      {failure === "llm_rate_limit" && (
        <p className="text-muted-foreground">
          The chosen model answers 429; the fallback is {options.fallback_model}.
        </p>
      )}
    </fieldset>
  );
}
