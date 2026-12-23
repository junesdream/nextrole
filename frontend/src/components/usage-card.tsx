import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import type { Usage } from "@/lib/api";

export function UsageCard({ usage }: { usage: Usage }) {
  return (
    <Card size="sm">
      <CardHeader>
        <CardTitle>
          <h2>Today&apos;s usage</h2>
        </CardTitle>
      </CardHeader>
      <CardContent>
        <dl className="grid grid-cols-2 gap-y-1">
          <dt className="text-muted-foreground">Used</dt>
          <dd className="text-right">USD {usage.cost_usd.toFixed(4)}</dd>
          <dt className="text-muted-foreground">Daily budget</dt>
          <dd className="text-right">USD {usage.budget_usd.toFixed(2)}</dd>
          <dt className="text-muted-foreground">Remaining</dt>
          <dd className="text-right">USD {usage.remaining_usd.toFixed(4)}</dd>
        </dl>
        <p className="mt-3 text-xs text-muted-foreground">
          Resets at 00:00 UTC.
        </p>
      </CardContent>
    </Card>
  );
}
