// Whose language the browser currently holds. No runtime imports, so that
// `node --test` can load this file (tests/language-rules.test.mjs).
import type { Language } from "./languages";

const GUEST = "guest";

export type LanguageStore = {
  owner: () => string | null;
  setOwner: (owner: string) => void;
  setLanguage: (language: Language) => void;
};

type Items = { key: string; value: string }[];

// The saved preference in "My memory" items, if there is a supported one
export function savedLanguage(items: Items): Language | undefined {
  const value = items.find((item) => item.key === "language")?.value;
  return ["en", "de", "es", "it", "fr"].find((code) => code === value) as
    | Language
    | undefined;
}

// Call when the login changes (userId null = logged out). A choice made by
// someone else is dropped; after a login the saved preference is applied.
export async function syncLanguage(
  userId: number | null,
  store: LanguageStore,
  loadItems: () => Promise<Items>,
  isCurrent: () => boolean,
): Promise<void> {
  const owner = userId === null ? GUEST : String(userId);
  // Same person as before, e.g. after a reload: keep the menu choice
  if (store.owner() === owner) return;
  store.setLanguage("en");
  if (userId === null) {
    store.setOwner(GUEST);
    return;
  }
  // Nobody's until the preference is loaded, so a failed load is tried again
  store.setOwner("");
  const items = await loadItems();
  if (!isCurrent()) return;
  const saved = savedLanguage(items);
  if (saved) store.setLanguage(saved);
  store.setOwner(owner);
}
