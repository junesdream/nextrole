// Header links. No hooks, so the server-rendered header can use it. Pages that
// need a login handle that themselves.
import Link from "next/link";

import { BACKEND_PAGES, DEMO } from "@/lib/demo";

const LINKS = [
  { href: "/profile", label: "Profile" },
  { href: "/skill-gap", label: "Skill gap" },
  { href: "/learning-plan", label: "Learning plan" },
  { href: "/chat", label: "Chat" },
  { href: "/help", label: "Help" },
  { href: "/knowledge-base", label: "Knowledge base" },
  { href: "/live-updates", label: "Live updates" },
  { href: "/analytics", label: "Analytics" },
].filter((link) => !DEMO || !BACKEND_PAGES.includes(link.href));

export function MainNav() {
  return (
    <nav aria-label="Main" className="mx-auto w-full max-w-4xl px-4 pb-2 sm:px-6">
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted-foreground">
        {LINKS.map((link) => (
          <li key={link.href}>
            <Link href={link.href} className="hover:text-foreground">
              {link.label}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
