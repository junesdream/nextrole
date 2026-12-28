// Frame of every guest page: title, "Example" label and what it means
import Link from "next/link";
import type { ReactNode } from "react";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { DEMO } from "@/lib/demo";

export function ExamplePage({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="w-full max-w-xl space-y-6 text-sm">
      <div>
        <Link href="/" className="text-primary hover:underline">
          ← Back to start
        </Link>
        <h1 className="mt-2 flex items-center gap-2 text-2xl font-semibold">
          {title}
          <span className="rounded-full border border-primary px-2 py-0.5 text-xs font-medium text-primary">
            Example
          </span>
        </h1>
        <p className="mt-1 text-muted-foreground">
          Invented data, read-only. Nothing is sent or saved.
          {!DEMO && (
            <>
              {" "}
              <Link href="/login" className="text-primary underline">
                Log in
              </Link>{" "}
              to use your own.
            </>
          )}
        </p>
      </div>
      {children}
    </div>
  );
}

export function ExampleCard({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <h2>{title}</h2>
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-2">{children}</CardContent>
    </Card>
  );
}

export function ExampleList({ items }: { items: string[] }) {
  return (
    <ul className="list-disc pl-5">
      {items.map((item) => (
        <li key={item}>{item}</li>
      ))}
    </ul>
  );
}
