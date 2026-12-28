import type { AdEvidence, SkillEvidence } from "@/lib/api";

export function AdQuotes({ ads }: { ads: AdEvidence[] }) {
  return (
    <ul className="mt-1 space-y-1">
      {ads.map((ad) => (
        <li key={ad.ad_id} className="text-muted-foreground">
          <span className="font-medium">Ad {ad.ad_id}</span>
          {ad.method === "verified" && " (in other words)"}: “{ad.quote}”
        </li>
      ))}
    </ul>
  );
}

// The job ads that mention one skill. Nothing if the skill was not searched at all (older saved results)
export function EvidenceNote({ evidence }: { evidence?: SkillEvidence }) {
  if (!evidence) {
    return null;
  }
  if (evidence.status !== "found") {
    return (
      <p className="text-xs text-muted-foreground">
        {evidence.status === "none"
          ? "no supporting ad"
          : "No ad names this skill. Other wordings were not checked."}
      </p>
    );
  }
  return (
    <details className="text-xs">
      <summary className="cursor-pointer text-primary">
        Mentioned in {evidence.ads.map((ad) => `ad ${ad.ad_id}`).join(", ")}
      </summary>
      <AdQuotes ads={evidence.ads} />
    </details>
  );
}

// Missing required skills, each with its job ads
export function MissingList({
  skills,
  evidence,
}: {
  skills: string[];
  evidence: SkillEvidence[];
}) {
  return (
    <div className="space-y-2">
      <h3 className="font-medium">Missing (required) ({skills.length})</h3>
      {skills.length === 0 && <p className="text-muted-foreground">None.</p>}
      <ul className="space-y-2">
        {skills.map((skill) => (
          <li key={skill}>
            <span className="rounded-lg bg-muted px-2.5 py-1">{skill}</span>
            <div className="mt-1.5">
              <EvidenceNote
                evidence={evidence.find((e) => e.skill === skill)}
              />
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
