"use client";

import { useId, useState } from "react";

import { fullValue } from "@/components/memory/format";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { LANGUAGES } from "@/lib/language";
import { MEMORY_KEYS, type Memory, type MemoryKey } from "@/lib/memory-api";

const KEY_HELP: Record<MemoryKey, string> = {
  language: `One of: ${LANGUAGES.map((l) => l.label).join(", ")}`,
  answer_length: "short or detailed",
  target_role: "e.g. Data engineer",
  note: "Short facts for the coach, e.g. 'I can study 10 hours per week'",
  cv: "Your CV text (saved only if you ticked 'Remember my CV')",
};

const FIELD =
  "w-full rounded-lg border border-input bg-transparent px-2.5 py-2 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50";

export function MemoryEditor({
  items,
  busy,
  onSave,
}: {
  items: Memory[];
  busy: boolean;
  onSave: (key: MemoryKey, value: string) => Promise<boolean>;
}) {
  const id = useId();
  const [key, setKey] = useState<MemoryKey>(MEMORY_KEYS[0]);
  // null: nothing typed yet, so the saved value is shown
  const [draft, setDraft] = useState<string | null>(null);
  const saved = items.find((item) => item.key === key);
  const value = draft ?? (saved ? fullValue(saved) : "");

  async function save() {
    if (await onSave(key, value)) setDraft(null);
  }

  return (
    <section className="space-y-3">
      <h2 className="text-lg font-semibold">Add or edit</h2>
      <div className="space-y-1.5">
        <Label htmlFor={`${id}-key`}>Key</Label>
        <select
          id={`${id}-key`}
          value={key}
          disabled={busy}
          onChange={(e) => {
            setKey(e.target.value as MemoryKey);
            setDraft(null);
          }}
          // The options need a solid background in the dark theme
          className={`${FIELD} [&>option]:bg-popover`}
        >
          {MEMORY_KEYS.map((name) => (
            <option key={name} value={name}>
              {items.some((item) => item.key === name)
                ? `${name} (saved)`
                : name}
            </option>
          ))}
        </select>
      </div>
      <div className="space-y-1.5">
        <Label htmlFor={`${id}-value`}>Value</Label>
        <textarea
          id={`${id}-value`}
          aria-describedby={`${id}-help`}
          rows={key === "cv" ? 10 : 3}
          value={value}
          disabled={busy}
          onChange={(e) => setDraft(e.target.value)}
          className={FIELD}
        />
        <p id={`${id}-help`} className="text-xs text-muted-foreground">
          {KEY_HELP[key]}
        </p>
      </div>
      <Button disabled={busy} onClick={save}>
        Save
      </Button>
    </section>
  );
}
