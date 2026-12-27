// Reads Server-Sent Events from a fetch() response (EventSource cannot POST or send headers).
// Only what the backend's api/progress.py sends: one "event" and one "data" line (JSON) per block.
// No imports, so that `node --test` can load this file (tests/progress.test.mjs).

export type ServerEvent = { event: string; data: unknown };

function parse(block: string): ServerEvent | null {
  let event = "";
  let data = "";
  for (const line of block.split("\n")) {
    if (line.startsWith("event: ")) event = line.slice(7);
    else if (line.startsWith("data: ")) data = line.slice(6);
  }
  return event && data ? { event, data: JSON.parse(data) as unknown } : null;
}

export async function* readEvents(
  body: ReadableStream<Uint8Array>,
): AsyncGenerator<ServerEvent> {
  const reader = body.getReader();
  // stream: true keeps a character that is split between two chunks
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) return;
      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split("\n\n");
      buffer = blocks.pop() ?? ""; // not complete yet
      for (const block of blocks) {
        const event = parse(block);
        if (event) yield event;
      }
    }
  } finally {
    reader.cancel().catch(() => {});
  }
}
