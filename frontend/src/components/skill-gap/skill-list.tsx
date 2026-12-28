import type { CoveredSkill, MatchedSkill, OccupationGap } from "@/lib/api";

const SHOWN = 15;

const Chips = ({ skills }: { skills: string[] }) => (
  <ul className="flex flex-wrap gap-2">
    {skills.map((skill) => (
      <li key={skill} className="rounded-lg bg-muted px-2.5 py-1">
        {skill}
      </li>
    ))}
  </ul>
);

export function SkillList({ title, skills }: { title: string; skills: string[] }) {
  const rest = skills.slice(SHOWN);
  return (
    <div className="space-y-2">
      <h3 className="font-medium">
        {title} ({skills.length})
      </h3>
      {skills.length === 0 && <p className="text-muted-foreground">None.</p>}
      <Chips skills={skills.slice(0, SHOWN)} />
      {rest.length > 0 && (
        <details>
          <summary className="cursor-pointer text-primary">
            {rest.length} more
          </summary>
          <div className="mt-2">
            <Chips skills={rest} />
          </div>
        </details>
      )}
    </div>
  );
}

// Nice-to-have skills of the occupation: those that job ads name come first, the rest is collapsed
export function NiceToHaveList({ gap }: { gap: OccupationGap }) {
  const { optional_missing: skills, optional_mentioned: mentioned } = gap;
  const named = new Set(mentioned.map((item) => item.skill));
  const other = skills.filter((skill) => !named.has(skill));
  return (
    <div className="space-y-2">
      <h3 className="font-medium">Missing (nice to have) ({skills.length})</h3>
      {skills.length === 0 && <p className="text-muted-foreground">None.</p>}
      {skills.length > 0 && (
        <p className="text-xs text-muted-foreground">
          {mentioned.length > 0
            ? "Named in job ads of this occupation, with the number of ads."
            : "No job ad of this occupation names any of these skills."}
        </p>
      )}
      <Chips
        skills={mentioned.map(
          ({ skill, ad_count }) =>
            `${skill} · ${ad_count} ${ad_count === 1 ? "ad" : "ads"}`,
        )}
      />
      {other.length > 0 && (
        <details>
          <summary className="cursor-pointer text-primary">
            Other ESCO skills ({other.length})
          </summary>
          <div className="mt-2">
            <Chips skills={other} />
          </div>
        </details>
      )}
    </div>
  );
}

// Which of your skills matched a skill in "You have" by name
export function MatchList({ matches }: { matches: MatchedSkill[] }) {
  if (matches.length === 0) {
    return null;
  }
  return (
    <details>
      <summary className="cursor-pointer text-primary">
        Matched by name ({matches.length})
      </summary>
      <ul className="mt-2 space-y-1">
        {matches.map((item) => (
          <li key={item.required_skill}>
            <span className="font-medium">{item.required_skill}</span>: your
            skill {item.user_skill}
            {item.method === "similar" &&
              ` (similar name, ${item.similarity.toFixed(2)})`}
          </li>
        ))}
      </ul>
    </details>
  );
}

// Why a required skill counts as one you have
export function CoveredList({ covered }: { covered: CoveredSkill[] }) {
  if (covered.length === 0) {
    return (
      <p className="text-muted-foreground">
        No skills were counted as covered.
      </p>
    );
  }
  return (
    <details>
      <summary className="cursor-pointer text-primary">
        Covered by your other skills ({covered.length})
      </summary>
      <ul className="mt-2 space-y-1">
        {covered.map((item) => (
          <li key={item.required_skill}>
            <span className="font-medium">{item.required_skill}</span>: covered
            by {item.covered_by}. {item.reason}
          </li>
        ))}
      </ul>
    </details>
  );
}
