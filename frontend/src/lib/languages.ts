// Free of React, so Server Components can import it too.
export const LANGUAGES = [
  { code: "en", label: "English" },
  { code: "de", label: "Deutsch" },
  { code: "es", label: "Español" },
  { code: "it", label: "Italiano" },
  { code: "fr", label: "Français" },
] as const;

export type Language = (typeof LANGUAGES)[number]["code"];
