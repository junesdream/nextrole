"use client";

import Link from "next/link";
import { useId } from "react";

import { DropZone } from "@/components/profile/drop-zone";
import { SkillsEditor } from "@/components/profile/skills-editor";
import { useProfile } from "@/components/profile/use-profile";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const MAX_CV_CHARS = 20000; // checked by the API (config.MAX_CV_CHARS)

export function ProfileForm() {
  const { form, change, loaded, busy, error, saved, readPdf, extract, save } =
    useProfile();
  const id = useId();
  const disabled = busy !== null;
  const tooLong = form.cv_text.length > MAX_CV_CHARS;

  return (
    <div className="w-full max-w-xl space-y-6">
      <div>
        <Link href="/" className="text-sm text-primary hover:underline">
          ← Back to overview
        </Link>
        <h1 className="mt-2 text-2xl font-semibold">Profile</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Your CV is sent to the LLM (via OpenRouter) only to extract skills. It
          is saved only if you tick &quot;Remember my CV&quot;. Role and skills
          are saved in your account.
        </p>
      </div>

      {!loaded && busy === "loading" && (
        <p className="text-muted-foreground">Loading…</p>
      )}
      {!loaded && error && (
        <p role="alert" className="text-sm text-destructive">
          {error} Reload the page to try again.
        </p>
      )}

      {loaded && (
        <>
          <Card>
            <CardHeader>
              <CardTitle>
                <h2>Your CV</h2>
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-1.5">
                <Label htmlFor={`${id}-role`}>Target role</Label>
                <Input
                  id={`${id}-role`}
                  value={form.target_role}
                  placeholder="e.g. Web developer"
                  disabled={disabled}
                  onChange={(e) => change({ target_role: e.target.value })}
                />
              </div>
              <DropZone onFile={readPdf} disabled={disabled} />
              <div className="space-y-1.5">
                <Label htmlFor={`${id}-cv`}>Or paste the text</Label>
                <textarea
                  id={`${id}-cv`}
                  rows={10}
                  value={form.cv_text}
                  disabled={disabled}
                  onChange={(e) => change({ cv_text: e.target.value })}
                  className="w-full rounded-lg border border-input bg-transparent px-2.5 py-2 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50"
                />
                <p
                  className={`text-xs ${tooLong ? "text-destructive" : "text-muted-foreground"}`}
                >
                  {form.cv_text.length} / {MAX_CV_CHARS} characters
                </p>
              </div>
              <Button
                disabled={disabled || tooLong || !form.cv_text.trim()}
                onClick={extract}
              >
                {busy === "extract" ? "Extracting skills…" : "Extract skills"}
              </Button>
              <p className="text-xs text-muted-foreground">
                Extracting replaces the skill list below.
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>
                <h2>Your skills</h2>
              </CardTitle>
            </CardHeader>
            <CardContent>
              <SkillsEditor
                skills={form.skills}
                disabled={disabled}
                onChange={(skills) => change({ skills })}
              />
            </CardContent>
          </Card>

          <div className="space-y-3">
            {(["remember_role", "remember_cv"] as const).map((key) => (
              <label key={key} className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  className="accent-primary"
                  checked={form[key]}
                  disabled={disabled}
                  onChange={(e) =>
                    change(
                      key === "remember_role"
                        ? { remember_role: e.target.checked }
                        : { remember_cv: e.target.checked },
                    )
                  }
                />
                {key === "remember_role"
                  ? "Remember my target role"
                  : "Remember my CV (unticked: a saved CV is deleted)"}
              </label>
            ))}
            <p aria-live="polite" className="text-sm text-muted-foreground">
              {busy === "pdf" && "Reading the PDF…"}
              {saved && "Profile saved."}
            </p>
            {error && (
              <p role="alert" className="text-sm text-destructive">
                {error}
              </p>
            )}
            <Button size="lg" disabled={disabled} onClick={save}>
              {busy === "save" ? "Saving…" : "Save profile"}
            </Button>
          </div>
        </>
      )}
    </div>
  );
}
