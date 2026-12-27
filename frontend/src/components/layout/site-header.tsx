import Link from "next/link";

import { AccountNav } from "@/components/layout/account-nav";
import { LanguageMenu } from "@/components/layout/language-menu";
import { Logo } from "@/components/layout/logo";
import { MainNav } from "@/components/layout/main-nav";
import { ThemeToggle } from "@/components/layout/theme-toggle";

export function SiteHeader() {
  return (
    <header className="border-b bg-background/80 backdrop-blur">
      <div className="mx-auto flex h-14 w-full max-w-4xl items-center justify-between gap-2 px-4 sm:px-6">
        <Link href="/" className="flex shrink-0 items-center gap-2 font-semibold">
          <Logo className="size-6" />
          NextRole
        </Link>
        <div className="flex min-w-0 items-center gap-1">
          <LanguageMenu />
          <ThemeToggle />
          <AccountNav />
        </div>
      </div>
      <MainNav />
    </header>
  );
}
