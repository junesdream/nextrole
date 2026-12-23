import { AuthCard, type AuthMode } from "@/components/start/auth-card";
import { LetterRain } from "@/components/start/letter-rain";

const STEPS = [
  { title: "CV", text: "Start with the experience you already have." },
  { title: "Skill gap", text: "See what your target role asks for on top." },
  { title: "Learning plan", text: "Close the gap one step at a time." },
];

export function StartPage({ mode }: { mode: AuthMode }) {
  return (
    <div className="flex w-full flex-col items-center gap-6 text-center">
      <LetterRain />
      <h1 className="max-w-xl text-3xl font-semibold tracking-tight text-balance sm:text-4xl">
        Turn your CV into a plan for your next role.
      </h1>
      <ol className="flex w-full max-w-sm flex-col gap-2 text-left">
        {STEPS.map((step, index) => (
          <li key={step.title} className="soft-card rounded-xl bg-card px-4 py-2.5">
            <p className="text-sm font-medium">
              {index + 1}. {step.title}
            </p>
            <p className="text-xs text-muted-foreground">{step.text}</p>
          </li>
        ))}
      </ol>
      {/* The key starts an empty form when the mode changes */}
      <AuthCard key={mode} mode={mode} />
    </div>
  );
}
