// Run with `npm test`, see guest.test.mjs.
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  analysisLabel,
  analysisLine,
  applyEvent,
  chatLabel,
  chatLine,
  NO_PROGRESS,
} from "../src/lib/progress.ts";
import { readEvents } from "../src/lib/sse.ts";

function body(chunks) {
  return new ReadableStream({
    start(controller) {
      chunks.forEach((chunk) => controller.enqueue(chunk));
      controller.close();
    },
  });
}

const step = (id, name, state, seconds = null, saved = false) => ({ id, name, state, seconds, saved });

test("events are read, also when split between chunks and inside a character", async () => {
  const bytes = new TextEncoder().encode(
    'event: progress\ndata: {"fraction":0.5,"text":"Zürich"}\n\nevent: result\ndata: {"a":"x\\ny"}\n\n',
  );
  for (let cut = 0; cut <= bytes.length; cut++) {
    const events = [];
    for await (const event of readEvents(body([bytes.slice(0, cut), bytes.slice(cut)]))) {
      events.push(event);
    }
    assert.deepEqual(events, [
      { event: "progress", data: { fraction: 0.5, text: "Zürich" } },
      { event: "result", data: { a: "x\ny" } },
    ]);
  }
});

test("an unfinished event is not delivered", async () => {
  const events = [];
  const cut = new TextEncoder().encode('event: result\ndata: {"a":');
  for await (const event of readEvents(body([cut]))) events.push(event);
  assert.deepEqual(events, []);
});

test("chat progress follows the tool calls", () => {
  assert.equal(chatLabel(NO_PROGRESS), "Thinking...");
  let progress = applyEvent(NO_PROGRESS, "step", step("1", "search_knowledge", "running"));
  assert.equal(chatLabel(progress), "Calling search_knowledge ...");
  // The same tool again is a second line
  progress = applyEvent(progress, "step", step("2", "search_knowledge", "running"));
  progress = applyEvent(progress, "step", step("1", "search_knowledge", "done"));
  progress = applyEvent(progress, "step", step("2", "search_knowledge", "failed"));
  assert.deepEqual(progress.steps.map(chatLine), [
    "✓ search_knowledge done",
    "✗ search_knowledge failed",
  ]);
  assert.equal(chatLabel(progress), "Writing answer...");
});

test("analysis steps show their duration and whether they were saved", () => {
  const running = applyEvent(NO_PROGRESS, "step", step("a", "map_to_esco", "running"));
  assert.equal(analysisLabel(running), "Running map_to_esco...");
  assert.equal(analysisLine(step("a", "map_to_esco", "done", 1.23, true)), "✅ map_to_esco – 1.2 s (saved)");
  assert.equal(analysisLine(step("b", "create_learning_plan", "failed")), "⚠️ create_learning_plan failed");
});

test("live update progress replaces the bar and text", () => {
  const progress = applyEvent(NO_PROGRESS, "progress", { fraction: 0.4, text: "Page 2" });
  assert.deepEqual([progress.fraction, progress.text], [0.4, "Page 2"]);
});
