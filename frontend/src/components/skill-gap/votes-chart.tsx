type Props = {
  votes: Record<string, number>;
  // The occupation whose gap is shown
  selected: string;
  // Occupations that can be clicked
  available: string[];
  onSelect: (occupation: string) => void;
};

// Horizontal bars, largest first: which occupations the role search matched
export function VotesChart({ votes, selected, available, onSelect }: Props) {
  const rows = Object.entries(votes).sort(([, a], [, b]) => b - a);
  const max = Math.max(1, ...rows.map(([, hits]) => hits));

  return (
    <div className="space-y-2">
      <h3 className="font-medium">Occupation votes (search hits)</h3>
      <p className="text-xs text-muted-foreground">
        Click a bar to compare your skills with another occupation.
      </p>
      <ul className="space-y-1">
        {rows.map(([name, hits]) => (
          <li key={name}>
            <button
              type="button"
              aria-pressed={name === selected}
              disabled={!available.includes(name)}
              onClick={() => onSelect(name)}
              className="w-full rounded-lg p-1 text-left outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50 disabled:pointer-events-none"
            >
              <span className="flex justify-between gap-2">
                <span className={name === selected ? "font-medium" : ""}>
                  {name}
                </span>
                <span className="tabular-nums">{hits}</span>
              </span>
              <span
                aria-hidden="true"
                className={`mt-1 block h-2 rounded-r bg-primary ${name === selected ? "" : "opacity-40"}`}
                style={{ width: `${(hits / max) * 100}%` }}
              />
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
