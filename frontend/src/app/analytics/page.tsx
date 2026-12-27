"use client";

import Link from "next/link";

import { AnalyticsView } from "@/components/analytics/analytics-view";
import { useAuth } from "@/components/auth-provider";

// As in Streamlit: guests see the page with a request to log in
export default function AnalyticsPage() {
  const { user } = useAuth();

  return (
    <div className="w-full max-w-3xl space-y-6 text-sm">
      <h1 className="text-2xl font-semibold">Analytics</h1>
      {user === undefined && <p className="text-muted-foreground">Loading…</p>}
      {user === null && (
        <p>
          Please{" "}
          <Link href="/login" className="text-primary underline">
            log in
          </Link>{" "}
          to see analytics.
        </p>
      )}
      {/* The key drops all state when another user logs in */}
      {user && <AnalyticsView key={user.id} />}
    </div>
  );
}
