// How memory values are shown, as on the Streamlit page
import { LANGUAGES } from "@/lib/language";
import type { Memory } from "@/lib/memory-api";

const PREVIEW_CHARS = 80;

// Language codes are shown as names; other values stay as they are
export function fullValue({ key, value }: Memory): string {
  if (key !== "language") return value;
  return LANGUAGES.find((l) => l.code === value)?.label ?? value;
}

export function preview(memory: Memory): string {
  const text = fullValue(memory).replaceAll("\n", " ");
  return text.length <= PREVIEW_CHARS
    ? text
    : `${text.slice(0, PREVIEW_CHARS)}…`;
}
