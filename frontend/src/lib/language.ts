// The chosen language, kept in localStorage. It will later set the language
// of AI answers. The UI text stays English.
import { useSyncExternalStore } from "react";

export const LANGUAGES = [
  { code: "en", label: "English" },
  { code: "de", label: "Deutsch" },
  { code: "es", label: "Español" },
  { code: "it", label: "Italiano" },
  { code: "fr", label: "Français" },
] as const;

export type Language = (typeof LANGUAGES)[number]["code"];

const KEY = "nextrole.language";
const CHANGE_EVENT = "nextrole:language";

// Used when the browser blocks localStorage
let fallback: Language = "en";

function read(): Language {
  try {
    const stored = window.localStorage.getItem(KEY);
    return LANGUAGES.find((l) => l.code === stored)?.code ?? fallback;
  } catch {
    return fallback;
  }
}

export function setLanguage(language: Language) {
  fallback = language;
  try {
    window.localStorage.setItem(KEY, language);
  } catch {
    // The choice then only lasts until the page is reloaded
  }
  window.dispatchEvent(new Event(CHANGE_EVENT));
}

// "storage" reports a change made in another tab
function subscribe(onChange: () => void) {
  window.addEventListener(CHANGE_EVENT, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(CHANGE_EVENT, onChange);
    window.removeEventListener("storage", onChange);
  };
}

export function useLanguage(): Language {
  return useSyncExternalStore(subscribe, read, () => "en");
}
