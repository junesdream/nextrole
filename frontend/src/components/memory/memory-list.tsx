"use client";

import { useState } from "react";

import { preview } from "@/components/memory/format";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import type { Memory } from "@/lib/memory-api";

export function MemoryList({
  items,
  busy,
  onDelete,
}: {
  items: Memory[];
  busy: boolean;
  onDelete: (id: number) => void;
}) {
  // The item that waits for the confirmation
  const [confirming, setConfirming] = useState<number | null>(null);

  return (
    <ul className="space-y-3">
      {items.map((item) => (
        <li key={item.id}>
          <Card size="sm">
            <CardContent className="space-y-2">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="font-medium">{item.key}</p>
                  <p className="break-words">{preview(item)}</p>
                  <p className="text-xs text-muted-foreground">
                    Source: {item.source} · Updated:{" "}
                    {item.updated_at.replace("T", " ").slice(0, 16)}
                  </p>
                </div>
                {confirming !== item.id && (
                  <Button
                    variant="destructive"
                    size="sm"
                    aria-label={`Delete ${item.key}`}
                    disabled={busy}
                    onClick={() => setConfirming(item.id)}
                  >
                    Delete
                  </Button>
                )}
              </div>
              {confirming === item.id && (
                <div className="flex flex-wrap items-center gap-2">
                  <p role="alert">Delete this item for good?</p>
                  <Button
                    variant="destructive"
                    size="sm"
                    disabled={busy}
                    onClick={() => {
                      setConfirming(null);
                      onDelete(item.id);
                    }}
                  >
                    Yes, delete
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => setConfirming(null)}
                  >
                    Cancel
                  </Button>
                </div>
              )}
            </CardContent>
          </Card>
        </li>
      ))}
    </ul>
  );
}
