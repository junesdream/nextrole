import Link from "next/link";

export function SiteFooter() {
  return (
    <footer className="border-t">
      <div className="mx-auto flex w-full max-w-4xl flex-wrap items-center justify-center gap-x-4 gap-y-1 px-4 py-4 text-sm text-muted-foreground sm:px-6">
        <span>
          © 2026 NextRole · Built by{" "}
          {/* Darker shades on light, lighter shades on dark, for contrast */}
          <span className="bg-[linear-gradient(90deg,var(--color-red-600),var(--color-orange-700),var(--color-yellow-700),var(--color-green-700),var(--color-blue-600),var(--color-violet-600))] bg-clip-text font-medium text-transparent dark:bg-[linear-gradient(90deg,var(--color-red-400),var(--color-orange-400),var(--color-yellow-400),var(--color-green-400),var(--color-blue-400),var(--color-violet-400))]">
            RainbowDev
          </span>
        </span>
        <Link
          href="/help"
          className="underline underline-offset-4 hover:text-foreground"
        >
          Help
        </Link>
        <a
          href="https://github.com/junesdream/nextrole"
          className="underline underline-offset-4 hover:text-foreground"
        >
          GitHub
        </a>
      </div>
    </footer>
  );
}
