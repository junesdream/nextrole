"use client";

import { useState } from "react";

import { EvidenceNote } from "@/components/skill-gap/evidence";
import { Button } from "@/components/ui/button";
import type { SkillEvidence } from "@/lib/api";

type Props = {
  missing: string[]; // in gap priority order
  evidence: SkillEvidence[];
  max: number;
  disabled: boolean;
  onUpdate: (skills: string[]) => void;
};

// The missing skills with checkboxes, to focus the plan on some of them
export function FocusPicker(props: Props) {
  const { missing, evidence, max, disabled, onUpdate } = props;
  const [checked, setChecked] = useState<string[]>([]);
  const selected = missing.filter((skill) => checked.includes(skill));

  return (
    <div className="space-y-2">
      <h3 className="font-medium">Missing (required) ({missing.length})</h3>
      <p className="text-xs text-muted-foreground">
        Select skills to focus your plan on.
      </p>
      <ul className="max-h-64 space-y-1 overflow-y-auto">
        {missing.map((skill) => (
          <li key={skill}>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                className="accent-primary"
                checked={checked.includes(skill)}
                onChange={(e) =>
                  setChecked(
                    e.target.checked
                      ? [...checked, skill]
                      : checked.filter((s) => s !== skill),
                  )
                }
              />
              {skill}
            </label>
            {/* Outside the label: opening the quotes must not tick the box */}
            <div className="pl-6">
              <EvidenceNote
                evidence={evidence.find((e) => e.skill === skill)}
              />
            </div>
          </li>
        ))}
      </ul>
      {selected.length > max && (
        <p className="text-xs text-muted-foreground">
          {selected.length} skills selected: only the first {max} (gap priority
          order) are planned: {selected.slice(0, max).join(", ")}
        </p>
      )}
      <Button
        variant="outline"
        disabled={disabled || selected.length === 0}
        onClick={() => onUpdate(selected)}
      >
        Update plan for selected skills
      </Button>
    </div>
  );
}
