"use client";

import { XIcon } from "lucide-react";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

type Props = {
  skills: string[];
  onChange: (skills: string[]) => void;
  disabled: boolean;
};

export function SkillsEditor({ skills, onChange, disabled }: Props) {
  const id = useId();
  const [draft, setDraft] = useState("");

  function add() {
    const name = draft.trim();
    if (!name) return;
    const known = skills.some((s) => s.toLowerCase() === name.toLowerCase());
    if (!known) onChange([...skills, name]);
    setDraft("");
  }

  return (
    <div className="space-y-3">
      {skills.length === 0 ? (
        <p className="text-muted-foreground">
          No skills yet. Extract them from your CV or add them here.
        </p>
      ) : (
        <ul className="flex flex-wrap gap-2">
          {skills.map((skill) => (
            <li
              key={skill}
              className="flex items-center gap-1 rounded-lg bg-muted py-1 pr-1 pl-2.5"
            >
              {skill}
              <Button
                variant="ghost"
                size="icon-xs"
                aria-label={`Remove ${skill}`}
                disabled={disabled}
                onClick={() => onChange(skills.filter((s) => s !== skill))}
              >
                <XIcon />
              </Button>
            </li>
          ))}
        </ul>
      )}
      <div className="space-y-1.5">
        <Label htmlFor={id}>Add a skill</Label>
        <div className="flex gap-2">
          <Input
            id={id}
            value={draft}
            maxLength={100}
            disabled={disabled}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              // Not while an input method is still composing a character
              if (e.key === "Enter" && !e.nativeEvent.isComposing) {
                e.preventDefault();
                add();
              }
            }}
          />
          <Button variant="outline" disabled={disabled} onClick={add}>
            Add
          </Button>
        </div>
      </div>
    </div>
  );
}
