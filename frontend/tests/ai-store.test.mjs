// Run with `npm test`, see guest.test.mjs.
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { test } from "node:test";

import { createAiStore } from "../src/lib/ai-store.ts";

const KEY = "sk-or-v1-test-0000";
const MODEL = "google/gemini-3.8-flash";

function memory() {
  const items = new Map();
  return {
    items,
    getItem: (key) => items.get(key) ?? null,
    setItem: (key, value) => items.set(key, value),
    removeItem: (key) => items.delete(key),
  };
}

test("model and key are sent as headers, only if set", () => {
  const store = createAiStore(memory);
  assert.deepEqual(store.headers(), {});
  const storage = memory();
  const chosen = createAiStore(() => storage);
  chosen.setModel(MODEL);
  chosen.setApiKey(`  ${KEY} `);
  assert.deepEqual(chosen.headers(), {
    "X-NextRole-Model": MODEL,
    "X-OpenRouter-Key": KEY,
  });
});

test("logout removes everything", () => {
  const storage = memory();
  const store = createAiStore(() => storage);
  store.claim(1);
  store.setModel(MODEL);
  store.setApiKey(KEY);
  store.clear();
  assert.equal(storage.items.size, 0);
  assert.deepEqual(store.headers(), {});
});

test("the key stays for the same user and is dropped for another one", () => {
  const storage = memory();
  const store = createAiStore(() => storage);
  store.claim(1);
  store.setApiKey(KEY);
  store.claim(1); // e.g. after a reload
  assert.equal(store.apiKey(), KEY);
  store.claim(2);
  assert.equal(store.apiKey(), "");
});

test("works and clears when the browser blocks storage", () => {
  const store = createAiStore(() => {
    throw new Error("blocked");
  });
  store.setApiKey(KEY);
  assert.equal(store.apiKey(), KEY);
  store.clear();
  assert.equal(store.apiKey(), "");
});

test("an invalid key is not sent, and the message does not repeat it", () => {
  const store = createAiStore(memory);
  const storage = memory();
  const bad = createAiStore(() => storage);
  bad.setApiKey("secret key with spaces");
  assert.throws(() => bad.headers(), (e) => !e.message.includes("secret"));
  assert.deepEqual(store.headers(), {});
});

test("a simulated failure is sent without the key and removed on logout", () => {
  const storage = memory();
  const store = createAiStore(() => storage);
  store.setApiKey(KEY);
  store.setFailure("timeout", "map_to_esco");
  const failure = { "X-NextRole-Failure": "timeout", "X-NextRole-Failure-Tool": "map_to_esco" };
  assert.deepEqual(store.simulationHeaders(), failure);
  assert.deepEqual(store.headers(), { ...failure, "X-OpenRouter-Key": KEY });
  store.setFailure("llm_rate_limit");
  assert.deepEqual(store.simulationHeaders(), { "X-NextRole-Failure": "llm_rate_limit" });
  store.clear();
  assert.deepEqual(store.headers(), {});
});

test("the key is never put into localStorage", () => {
  for (const name of ["ai.ts", "ai-store.ts"]) {
    const source = readFileSync(new URL(`../src/lib/${name}`, import.meta.url), "utf8");
    assert.doesNotMatch(source, /localStorage/, name);
  }
});

test("every paid endpoint is called with postPaid or streamPaid", () => {
  const folder = new URL("../src/lib/", import.meta.url);
  const source = readdirSync(folder)
    .filter((name) => name.endsWith("api.ts"))
    .map((name) => readFileSync(new URL(name, folder), "utf8"))
    .join("\n");
  const paid = [
    '"/profile/extract"',
    '"/skill-gap"',
    '"/chat", \\{ message',
    '"/learning-plan", body',
    "`\\$\\{step\\(number\\)\\}/resources/search`",
    '"/knowledge/search"',
    '"/live-updates/run"',
  ];
  for (const path of paid) {
    assert.match(source, new RegExp(`(postPaid|streamPaid)(<[^(]*>)?\\(\\s*${path}`), path);
  }
});
