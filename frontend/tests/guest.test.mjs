// Run with `npm test` (needs a Node version that runs TypeScript files: 22.18+ or 23.6+).
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { test } from "node:test";

import * as example from "../src/lib/example-data.ts";
import { createGuestStore } from "../src/lib/guest-store.ts";

function memory() {
  const items = new Map();
  return {
    getItem: (key) => items.get(key) ?? null,
    setItem: (key, value) => items.set(key, value),
    removeItem: (key) => items.delete(key),
  };
}

test("guest mode is off until chosen, and can be left", () => {
  const storage = memory();
  const store = createGuestStore(() => storage);
  let changes = 0;
  store.subscribe(() => changes++);

  assert.equal(store.read(), false);
  store.set(true);
  assert.equal(store.read(), true);
  store.set(false);
  assert.equal(store.read(), false);
  assert.equal(changes, 2);
});

test("guest mode works when the browser blocks storage", () => {
  const store = createGuestStore(() => {
    throw new Error("blocked");
  });
  store.set(true);
  assert.equal(store.read(), true);
});

test("the example data has no contact details or links", () => {
  assert.doesNotMatch(JSON.stringify(example), /@|https?:|www\.|\+\d{6}/);
});

test("the example pages belong together", () => {
  const { EXAMPLE_PROFILE, EXAMPLE_GAP, EXAMPLE_PLAN } = example;
  for (const skill of EXAMPLE_GAP.have) assert.ok(EXAMPLE_PROFILE.skills.includes(skill));
  for (const step of EXAMPLE_PLAN.steps) assert.ok(EXAMPLE_GAP.missing.includes(step.skill));
});

test("the example views cannot call the API", () => {
  const folder = new URL("../src/components/guest/", import.meta.url);
  const views = readdirSync(folder).filter((name) => name.startsWith("example-"));
  assert.equal(views.length, 2);
  for (const name of views) {
    const source = readFileSync(new URL(name, folder), "utf8");
    assert.doesNotMatch(source, /fetch\(|@\/lib\/(?!example-data|demo")/, name);
  }
});
