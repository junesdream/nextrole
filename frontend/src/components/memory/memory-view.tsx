"use client";

import Link from "next/link";
import { useState } from "react";

import { MemoryEditor } from "@/components/memory/memory-editor";
import { MemoryList } from "@/components/memory/memory-list";
import { useMemory } from "@/components/memory/use-memory";
import { Button } from "@/components/ui/button";

export function MemoryView() {
  const { items, busy, error, notice, save, remove, removeAll, retry } =
    useMemory();
  const [confirmed, setConfirmed] = useState(false);

  async function deleteEverything() {
    if (await removeAll()) setConfirmed(false);
  }

  return (
    <div className="w-full max-w-xl space-y-6 text-sm">
      <div>
        <Link href="/" className="text-primary hover:underline">
          ← Back to overview
        </Link>
        <h1 className="mt-2 text-2xl font-semibold">My memory</h1>
        <p className="mt-1 text-muted-foreground">
          What NextRole remembers about you across sessions. It is stored in the
          local NextRole database and used to personalise answers. The coach
          only saves something when you ask it to.
        </p>
      </div>

      {!items && !error && <p className="text-muted-foreground">Loading…</p>}
      <p aria-live="polite">{notice}</p>
      {error && (
        <p role="alert" className="text-destructive">
          {error}
        </p>
      )}
      {!items && error && (
        <Button variant="outline" onClick={retry}>
          Try again
        </Button>
      )}

      {items && (
        <>
          {items.length === 0 ? (
            <p>
              Nothing saved yet. Ask the coach e.g. &quot;Remember that I prefer
              detailed answers&quot;, tick &quot;Remember my CV&quot; on the
              profile page, or add a preference below.
            </p>
          ) : (
            <MemoryList items={items} busy={busy} onDelete={remove} />
          )}

          <MemoryEditor items={items} busy={busy} onSave={save} />

          {/* Also shown without items: skills, plan and chat can still exist */}
          <section className="space-y-3">
            <h2 className="text-lg font-semibold">Delete all my data</h2>
            <label className="flex items-start gap-2">
              <input
                type="checkbox"
                className="mt-1 accent-primary"
                checked={confirmed}
                disabled={busy}
                onChange={(e) => setConfirmed(e.target.checked)}
              />
              I understand that all saved items, including my saved CV, my skill
              list, learning plan and chat history, are deleted for good.
            </label>
            <Button
              variant="destructive"
              disabled={busy || !confirmed}
              onClick={deleteEverything}
            >
              Delete all my data
            </Button>
          </section>
        </>
      )}
    </div>
  );
}
