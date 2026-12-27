// The guest versions of Profile, Skill gap, Learning plan and Chat. Static:
// they only render example data and never call the API.
import { ExampleCard, ExampleList, ExamplePage } from "@/components/guest/example-page";
import {
  EXAMPLE_CHAT,
  EXAMPLE_GAP,
  EXAMPLE_PLAN,
  EXAMPLE_PROFILE,
} from "@/lib/example-data";

export function ExampleProfile() {
  return (
    <ExamplePage title="Profile">
      <ExampleCard title={`CV of ${EXAMPLE_PROFILE.name}`}>
        <p>
          <strong>Target role:</strong> {EXAMPLE_PROFILE.target_role}
        </p>
        <p className="whitespace-pre-line">{EXAMPLE_PROFILE.cv_text}</p>
      </ExampleCard>
      <ExampleCard title="Skills">
        <ExampleList items={EXAMPLE_PROFILE.skills} />
      </ExampleCard>
    </ExamplePage>
  );
}

export function ExampleSkillGap() {
  return (
    <ExamplePage title="Skill gap">
      <p>
        Matched occupation: <strong>{EXAMPLE_GAP.occupation}</strong>
      </p>
      <ExampleCard title="You have">
        <ExampleList items={EXAMPLE_GAP.have} />
      </ExampleCard>
      <ExampleCard title="Missing">
        <ExampleList items={EXAMPLE_GAP.missing} />
      </ExampleCard>
      <ExampleCard title="Nice to have">
        <ExampleList items={EXAMPLE_GAP.optional_missing} />
      </ExampleCard>
      <ExampleCard title="Job ads">
        {EXAMPLE_GAP.sources.map((source) => (
          <p key={source.title}>
            <strong>{source.title}:</strong> {source.snippet}
          </p>
        ))}
      </ExampleCard>
    </ExamplePage>
  );
}

export function ExampleLearningPlan() {
  return (
    <ExamplePage title="Learning plan">
      <p>{EXAMPLE_PLAN.summary}</p>
      {EXAMPLE_PLAN.steps.map((step, index) => (
        <ExampleCard key={step.skill} title={`${index + 1}. ${step.skill} (${step.duration_weeks} weeks)`}>
          <p>
            <strong>Why:</strong> {step.why}
          </p>
          <p>
            <strong>Action:</strong> {step.action}
          </p>
          <ExampleList items={step.deliverables} />
          <p className="text-muted-foreground">Evidence: {step.evidence}</p>
        </ExampleCard>
      ))}
    </ExamplePage>
  );
}

export function ExampleChat() {
  return (
    <ExamplePage title="Chat">
      <div className="space-y-4">
        {EXAMPLE_CHAT.map((message) => (
          <ExampleCard key={message.content} title={message.role === "user" ? "Alex" : "Career coach"}>
            <p>{message.content}</p>
          </ExampleCard>
        ))}
      </div>
    </ExamplePage>
  );
}
