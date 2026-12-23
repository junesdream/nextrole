"use client";

import { useAction } from "@/components/learning-plan/use-action";
import { Button } from "@/components/ui/button";
import { planApi } from "@/lib/plan-api";

const FORMATS = ["pdf", "csv", "json"] as const;

export function ExportButtons() {
  const { busy, error, run } = useAction();
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-2">
        {FORMATS.map((format) => (
          <Button
            key={format}
            variant="outline"
            disabled={busy}
            onClick={() => run(() => planApi.download(format))}
          >
            Download plan ({format.toUpperCase()})
          </Button>
        ))}
      </div>
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}
