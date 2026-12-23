import Link from "next/link";

const STEPS = [
  { href: "/profile", title: "1. Profile", text: "Add your CV and check your skills." },
  { href: "/skill-gap", title: "2. Skill gap", text: "See what your target role asks for on top." },
  { href: "/learning-plan", title: "3. Learning plan", text: "Close the gap one step at a time." },
];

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
    </ol>
  );
}
