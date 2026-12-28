import assert from "node:assert/strict";
import { test } from "node:test";

import { BACKEND_PAGES, isDemo } from "../src/lib/demo.ts";

test("demo mode only in production without an API URL", () => {
  assert.equal(isDemo("production", undefined), true);
  assert.equal(isDemo("production", ""), true);
  assert.equal(isDemo("production", "https://api.example.com"), false);
  assert.equal(isDemo("development", undefined), false);
  assert.equal(isDemo("test", undefined), false);
});

test("the demo keeps the start page and the guest pages", () => {
  for (const page of ["/", "/profile", "/skill-gap", "/learning-plan", "/chat", "/help"]) {
    assert.ok(!BACKEND_PAGES.includes(page), page);
  }
});
