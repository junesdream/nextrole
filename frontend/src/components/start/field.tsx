"use client";

import { useId } from "react";

import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

type FieldProps = {
  label: string;
  value: string;
  onChange: (value: string) => void;
  autoComplete: string;
  type?: "text" | "password";
};

// useId: a hidden page stays in the DOM, so fixed ids could appear twice
export function TextField({ label, onChange, ...props }: FieldProps) {
  const id = useId();
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{label}</Label>
      <Input
        id={id}
        onChange={(e) => onChange(e.target.value)}
        required
        {...props}
      />
    </div>
  );
}

export function PasswordField(props: Omit<FieldProps, "type">) {
  return <TextField type="password" {...props} />;
}
