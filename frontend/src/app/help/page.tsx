// Public and static. Same content as the Streamlit Help page (ui/help.py),
// with the facts that differ in this web app adjusted.
import type { Metadata } from "next";
import Link from "next/link";

import { Card, CardContent } from "@/components/ui/card";
import { BACKEND_PAGES, DEMO } from "@/lib/demo";
import { EXAMPLE_QUESTIONS } from "@/lib/examples";
import { LANGUAGES } from "@/lib/languages";

export const metadata: Metadata = { title: "Help · NextRole" };

// config.RATE_LIMIT_PER_MINUTE and config.USER_DAILY_BUDGET_USD
const REQUESTS_PER_MINUTE = 5;
const DAILY_BUDGET_USD = "0.50";

const PAGES = [
  {
    title: "Profile",
    href: "/profile",
    text: "Paste your CV or upload a PDF and enter your target role, e.g. “Web developer”.",
  },
  {
    title: "Skill gap",
    href: "/skill-gap",
    text: "See your matching occupation and the skills you have and miss. Click a bar in the occupation chart to compare with another occupation.",
  },
  {
    title: "Learning plan",
    href: "/learning-plan",
    text: "Get a plan with the job ads behind it (download as PDF, CSV or JSON). Select missing skills for a focused plan. Per step: find learning resources (Context7) and create a GitHub issue (preview, then confirm).",
  },
  {
    title: "Chat",
    href: "/chat",
    text: "Ask the career coach follow-up questions. It uses tools and cites job ads by ad_id. It can draft a GitHub issue for a skill; nothing is created until you confirm.",
  },
  {
    title: "My memory",
    href: "/memory",
    text: "See, edit and delete what NextRole remembers about you.",
  },
];

export default function HelpPage() {
  return (
    <div className="w-full max-w-xl space-y-6 text-sm">
      <div>
        <Link href="/" className="text-primary hover:underline">
          ← Back to overview
        </Link>
        <h1 className="mt-2 text-2xl font-semibold">Welcome to NextRole</h1>
        <p className="mt-1 text-muted-foreground">
          NextRole helps career changers move into IT. It reads your CV, finds
          your skills, compares them with real IT job ads and shows what is
          missing, with a learning plan and the job ads behind every step.
        </p>
      </div>

      <section className="space-y-3">
        <h2 className="text-lg font-semibold">How it works</h2>
        <p className="text-muted-foreground">
          {DEMO
            ? "This online demo shows these pages with example data."
            : "These pages need an account; log in or register first. The knowledge base and live updates pages can be read without one (searching and updating need a login), analytics needs a login."}
        </p>
        {PAGES.filter((page) => !DEMO || !BACKEND_PAGES.includes(page.href)).map((page) => (
          <Card key={page.href} size="sm">
            <CardContent>
              <h3 className="font-medium">
                <Link href={page.href} className="text-primary hover:underline">
                  {page.title}
                </Link>
              </h3>
              <p className="mt-1">{page.text}</p>
            </CardContent>
          </Card>
        ))}
      </section>

      <section className="space-y-2">
        <h2 className="text-lg font-semibold">Example questions</h2>
        <ul className="list-disc pl-5">
          {EXAMPLE_QUESTIONS.map((question) => (
            <li key={question}>{question}</li>
          ))}
        </ul>
        <p className="text-muted-foreground">
          You can ask in {LANGUAGES.map((l) => l.label).join(", ")}. Choose the
          answer language with the globe icon at the top.
        </p>
      </section>

      <section className="space-y-2">
        <h2 className="text-lg font-semibold">Good to know</h2>
        <ul className="list-disc space-y-1 pl-5">
          <li>
            <strong>Data:</strong> the knowledge base uses synthetic English job
            ads (JobSet, CC BY 4.0), IT subset of 1,248 ads. Use the results for
            learning and career orientation only, not for automated hiring
            decisions.
          </li>
          <li>
            <strong>Privacy:</strong> your CV is sent to the LLM (via
            OpenRouter) only for analysis and chat answers. The CV is stored
            only if you tick &quot;Remember my CV&quot; on the Profile page.
            Your target role, skills, learning plan and chat are saved in your
            account.
          </li>
          <li>
            <strong>Model and API key:</strong> after login, choose the model
            and, if you like, enter your own OpenRouter key under AI settings
            (the sliders icon at the top). The key is kept only in this browser
            tab, sent with requests that use AI, never saved or logged on the
            server, and removed when you log out. Scheduled live updates always
            use the server&apos;s key.
          </li>
          <li>
            <strong>Limits:</strong> max {REQUESTS_PER_MINUTE} requests per
            minute and a budget of USD {DAILY_BUDGET_USD} per day (resets at
            00:00 UTC), also with your own key.
          </li>
        </ul>
      </section>
    </div>
  );
}
