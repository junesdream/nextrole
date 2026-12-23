import Link from "next/link";

const COMING = [
  { title: "2. Skill gap", text: "See what your target role asks for on top." },
  { title: "3. Learning plan", text: "Close the gap one step at a time." },
];

// Only the Profile card is a link, so only it lifts on hover
export function StepCards() {
  return (
    <ol className="space-y-3">
      <li>
        <Link href="/profile" className="soft-card block rounded-xl bg-card p-4">
          <p className="font-medium">1. Profile</p>
          <p className="mt-1 text-sm text-muted-foreground">
            Add your CV and check your skills.
          </p>
        </Link>
      </li>
      {COMING.map((step) => (
        <li key={step.title} className="rounded-xl border border-dashed p-4">
          <div className="flex items-center justify-between gap-2">
            <p className="font-medium">{step.title}</p>
            <span className="rounded-lg bg-muted px-2 py-0.5 text-xs text-muted-foreground">
              coming soon
            </span>
          </div>
          <p className="mt-1 text-sm text-muted-foreground">{step.text}</p>
        </li>
      ))}
    </ol>
  );
}
