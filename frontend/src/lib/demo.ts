// Demo mode: a production build without a backend URL (the online demo). Only
// guest mode works then. No imports, so that `node --test` can load this file.

export function isDemo(nodeEnv: string | undefined, apiUrl: string | undefined): boolean {
  return nodeEnv === "production" && !apiUrl;
}

// Written out in full: Next.js only inlines literal process.env names
export const DEMO = isDemo(process.env.NODE_ENV, process.env.NEXT_PUBLIC_API_URL);

export const BACKEND_PAGES = [
  "/login",
  "/memory",
  "/knowledge-base",
  "/live-updates",
  "/analytics",
];
