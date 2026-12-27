import { useId, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { LiveStatus, Schedule } from "@/lib/live-api";

type Props = {
  status: LiveStatus;
  profileRole: string;
  busy: boolean;
  onSave: (schedule: Schedule) => void;
  onCancel: () => void;
};

// The parent sets a key from the saved schedule, so the fields reset after a change
export function ScheduleForm({
  status,
  profileRole,
  busy,
  onSave,
  onCancel,
}: Props) {
  const { schedule, intervals } = status;
  const [enabled, setEnabled] = useState(schedule.enabled);
  const [minutes, setMinutes] = useState(
    String(schedule.interval_minutes) in intervals
      ? schedule.interval_minutes
      : 60,
  );
  // null until the user types: the profile role may arrive later
  const [typed, setTyped] = useState<string | null>(null);
  const role = typed ?? (schedule.target_role || profileRole);
  const id = useId();

  function submit(e: FormEvent) {
    e.preventDefault();
    onSave({ enabled, interval_minutes: minutes, target_role: role });
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      <p className="text-muted-foreground">
        The schedule is shared by everyone who uses this server.
      </p>
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          className="accent-primary"
          checked={enabled}
          onChange={(e) => setEnabled(e.target.checked)}
        />
        Scheduled updates on (off = paused; settings are kept)
      </label>
      <label className="block space-y-1.5">
        <span className="font-medium">Interval</span>
        <select
          className="h-8 w-full rounded-lg border border-input bg-background px-2"
          value={minutes}
          onChange={(e) => setMinutes(Number(e.target.value))}
        >
          {Object.entries(intervals).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <div className="space-y-1.5">
        <Label htmlFor={id}>Target role for the digest</Label>
        <Input
          id={id}
          value={role}
          placeholder="e.g. Web developer"
          onChange={(e) => setTyped(e.target.value)}
        />
      </div>
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={busy}>
          Save schedule
        </Button>
        <Button
          type="button"
          variant="outline"
          disabled={busy}
          title="Turn scheduled updates off and clear interval and target role."
          onClick={onCancel}
        >
          Cancel schedule
        </Button>
      </div>
    </form>
  );
}
