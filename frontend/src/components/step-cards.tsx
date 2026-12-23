import Link from "next/link";

const STEPS = [
  { href: "/profile", title: "1. Profile", text: "Add your CV and check your skills." },
  { href: "/skill-gap", title: "2. Skill gap", text: "See what your target role asks for on top." },
];

// Only the cards that are links lift on hover
export function StepCards() {
  return (
    <ol className="space-y-3">
      {STEPS.map((step) => (
        <li key={step.href}>
          <Link href={step.href} className="soft-card block rounded-xl bg-card p-4">
            <p className="font-medium">{step.title}</p>
            <p className="mt-1 text-sm text-muted-foreground">{step.text}</p>
          </Link>
        </li>
      ))}
      <li className="rounded-xl border border-dashed p-4">
        <div className="flex items-center justify-between gap-2">
          <p className="font-medium">3. Learning plan</p>
          <span className="rounded-lg bg-muted px-2 py-0.5 text-xs text-muted-foreground">
            coming soon
          </span>
        </div>
        <p className="mt-1 text-sm text-muted-foreground">
          Close the gap one step at a time.
        </p>
      </li>
    </ol>
  );
}
