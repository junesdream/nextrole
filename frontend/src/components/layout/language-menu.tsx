"use client";

import { GlobeIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { LANGUAGES, setLanguage, useLanguage } from "@/lib/language";

export function LanguageMenu() {
  const language = useLanguage();
  const current = LANGUAGES.find((l) => l.code === language)?.label;

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        render={<Button variant="ghost" size="icon" />}
        aria-label={`Language: ${current}`}
        title="Language"
      >
        <GlobeIcon />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-40">
        <DropdownMenuRadioGroup value={language} onValueChange={setLanguage}>
          {LANGUAGES.map(({ code, label }) => (
            <DropdownMenuRadioItem key={code} value={code} closeOnClick>
              <span lang={code}>{label}</span>
            </DropdownMenuRadioItem>
          ))}
        </DropdownMenuRadioGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
