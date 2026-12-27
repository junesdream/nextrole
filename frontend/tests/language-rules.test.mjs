// Run with `npm test` (needs a Node version that runs TypeScript files: 22.18+ or 23.6+).
import assert from "node:assert/strict";
import { test } from "node:test";

import { savedLanguage, syncLanguage } from "../src/lib/language-rules.ts";

function browser(language = "en", owner = null) {
  const state = { language, owner };
  return {
    state,
    owner: () => state.owner,
    setOwner: (next) => (state.owner = next),
    setLanguage: (next) => (state.language = next),
  };
}

const saved = (value) => async () => [{ key: "language", value }];
const nothing = async () => [];
const current = () => true;

test("applies the saved language at login", async () => {
  const store = browser("fr", "guest");
  await syncLanguage(1, store, saved("de"), current);
  assert.deepEqual(store.state, { language: "de", owner: "1" });
});

test("does not carry a language over to another user", async () => {
  const store = browser("de", "1");
  await syncLanguage(null, store, nothing, current);
  assert.equal(store.state.language, "en");
  store.setLanguage("it"); // chosen while logged out
  await syncLanguage(2, store, nothing, current);
  assert.deepEqual(store.state, { language: "en", owner: "2" });
});

test("keeps the menu choice of the same person", async () => {
  const store = browser("es", "1");
  await syncLanguage(1, store, saved("de"), current);
  assert.equal(store.state.language, "es");
});

test("drops a late answer", async () => {
  const store = browser("en", "guest");
  await syncLanguage(1, store, saved("de"), () => false);
  assert.equal(store.state.language, "en");
});

test("after a failed load the next user does not inherit the choice", async () => {
  const store = browser("en", "guest");
  const fail = async () => {
    throw new Error("offline");
  };
  await assert.rejects(syncLanguage(1, store, fail, current));
  store.setLanguage("de");
  await syncLanguage(null, store, nothing, current);
  assert.equal(store.state.language, "en");
});

test("ignores missing and unsupported values", () => {
  assert.equal(savedLanguage([]), undefined);
  assert.equal(savedLanguage([{ key: "language", value: "xx" }]), undefined);
});
