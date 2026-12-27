// Horizontal bars in plain CSS, grouped by category. No hooks.

// Fixed order as in the Streamlit page: a series keeps its color when others are filtered out
export const COLORS = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300"];

export type Bar = { series: string; value: number };
export type Group = { label: string; bars: Bar[] };

type Props = {
  title: string; // what is measured
  groups: Group[];
  series?: string[]; // fixed order = fixed colors; omit for a single series
  format?: (value: number) => string;
  max?: number;
};

export function BarChart({ title, groups, series, format = String, max }: Props) {
  const top = max ?? Math.max(0, ...groups.flatMap((g) => g.bars.map((b) => b.value)));
  const color = (name: string) =>
    COLORS[Math.max(0, series?.indexOf(name) ?? 0) % COLORS.length];

  return (
    <figure className="space-y-2">
      <figcaption className="text-muted-foreground">{title}</figcaption>
      {series && series.length > 1 && (
        <ul className="flex flex-wrap gap-x-4 gap-y-1">
          {series.map((name) => (
            <li key={name} className="flex items-center gap-1.5">
              <span
                aria-hidden="true"
                className="size-2.5 rounded-sm"
                style={{ background: color(name) }}
              />
              {name}
            </li>
          ))}
        </ul>
      )}
      <ul className="space-y-2">
        {groups.map((group) => (
          <li key={group.label}>
            <p className="break-words">{group.label}</p>
            <ul className="space-y-0.5">
              {group.bars.map((bar) => (
                <li
                  key={bar.series}
                  className="flex items-center gap-2"
                  title={`${group.label} · ${bar.series}: ${format(bar.value)}`}
                >
                  <span className="sr-only">{bar.series}:</span>
                  <span className="flex-1" aria-hidden="true">
                    <span
                      className="block h-2 rounded-r"
                      style={{
                        width: `${top > 0 ? (bar.value / top) * 100 : 0}%`,
                        background: color(bar.series),
                      }}
                    />
                  </span>
                  <span className="w-16 shrink-0 text-right tabular-nums">
                    {format(bar.value)}
                  </span>
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ul>
    </figure>
  );
}
