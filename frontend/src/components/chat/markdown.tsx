import type { ReactNode } from "react";

// A small Markdown subset for model output. It only creates React elements, so raw HTML
// is shown as text. Links must be http(s); images are not loaded.
const INLINE =
  /(`[^`\n]+`)|(\*\*[^*\n]+\*\*)|(\*[^*\s][^*\n]*\*)|\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g;

export function ExternalLink({ href, children }: { href: string; children: ReactNode }) {
  if (!/^https?:\/\//i.test(href)) return <>{children}</>;
  return (
    <a href={href} target="_blank" rel="noreferrer" className="text-primary underline">
      {children}
    </a>
  );
}

function inline(text: string): ReactNode[] {
  const parts: ReactNode[] = [];
  let end = 0;
  for (const match of text.matchAll(INLINE)) {
    const [whole, code, bold, italic, label, url] = match;
    parts.push(text.slice(end, match.index));
    const key = match.index;
    if (code) parts.push(<code key={key} className="rounded bg-muted px-1">{code.slice(1, -1)}</code>);
    else if (bold) parts.push(<strong key={key}>{inline(bold.slice(2, -2))}</strong>);
    else if (italic) parts.push(<em key={key}>{inline(italic.slice(1, -1))}</em>);
    else parts.push(<ExternalLink key={key} href={url}>{label}</ExternalLink>);
    end = match.index + whole.length;
  }
  parts.push(text.slice(end));
  return parts;
}

const ITEM = /^\s*(?:[-*]|(\d+)\.)\s+(.*)$/;
const HEADING = /^#{1,6}\s+(.*)$/;

export function Markdown({ text }: { text: string }) {
  const lines = text.split("\n");
  const blocks: ReactNode[] = [];
  let i = 0;
  while (i < lines.length) {
    const key = i;
    const line = lines[i];
    const item = ITEM.exec(line);
    const heading = HEADING.exec(line);
    if (line.startsWith("```")) {
      const code: string[] = [];
      for (i++; i < lines.length && !lines[i].startsWith("```"); i++) code.push(lines[i]);
      i++;
      blocks.push(
        <pre key={key} className="overflow-x-auto rounded-lg bg-muted p-2 text-xs">{code.join("\n")}</pre>,
      );
    } else if (item) {
      const ordered = item[1] !== undefined;
      const items: ReactNode[] = [];
      for (let next = ITEM.exec(lines[i] ?? ""); next && (next[1] !== undefined) === ordered; next = ITEM.exec(lines[i] ?? "")) {
        items.push(<li key={i}>{inline(next[2])}</li>);
        i++;
      }
      blocks.push(
        ordered ? (
          <ol key={key} start={Number(item[1])} className="list-decimal pl-5">{items}</ol>
        ) : (
          <ul key={key} className="list-disc pl-5">{items}</ul>
        ),
      );
    } else if (heading) {
      blocks.push(<p key={key} className="font-semibold">{inline(heading[1])}</p>);
      i++;
    } else if (!line.trim()) {
      i++;
    } else {
      const paragraph = [line];
      for (i++; i < lines.length && lines[i].trim() && !ITEM.test(lines[i]) && !HEADING.test(lines[i]) && !lines[i].startsWith("```"); i++) {
        paragraph.push(lines[i]);
      }
      blocks.push(<p key={key} className="whitespace-pre-wrap">{inline(paragraph.join("\n"))}</p>);
    }
  }
  return <div className="space-y-2 break-words">{blocks}</div>;
}
