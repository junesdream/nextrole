// Chosen model and own OpenRouter key, kept only in this tab (sessionStorage).
// No imports, so that `node --test` can load this file (tests/ai-store.test.mjs).

const KEY = "nextrole.ai.key";
const MODEL = "nextrole.ai.model";
const OWNER = "nextrole.ai.owner"; // user id the values belong to
// Developer failure simulator; the server ignores it without NEXTROLE_DEV=1
const FAILURE = "nextrole.ai.failure";
const FAILURE_TOOL = "nextrole.ai.failure-tool";

// The same rule as in backend api/ai_choice.py
const KEY_FORMAT = /^[!-~]{8,200}$/;

type Storage = {
  getItem: (key: string) => string | null;
  setItem: (key: string, value: string) => void;
  removeItem: (key: string) => void;
};

export function createAiStore(storage: () => Storage) {
  // Used when the browser blocks sessionStorage
  const fallback = new Map<string, string>();
  const listeners = new Set<() => void>();

  function read(name: string): string {
    try {
      return storage().getItem(name) ?? "";
    } catch {
      return fallback.get(name) ?? "";
    }
  }

  function write(name: string, value: string) {
    if (value) fallback.set(name, value);
    else fallback.delete(name);
    try {
      if (value) storage().setItem(name, value);
      else storage().removeItem(name);
    } catch {
      // The choice then only lasts until the page is reloaded
    }
    listeners.forEach((listener) => listener());
  }

  function clear() {
    write(KEY, "");
    write(MODEL, "");
    write(OWNER, "");
    write(FAILURE, "");
    write(FAILURE_TOOL, "");
  }

  function simulationHeaders(): Record<string, string> {
    const headers: Record<string, string> = {};
    const failure = read(FAILURE);
    const tool = read(FAILURE_TOOL);
    if (failure) headers["X-NextRole-Failure"] = failure;
    if (failure && tool) headers["X-NextRole-Failure-Tool"] = tool;
    return headers;
  }

  return {
    apiKey: () => read(KEY),
    model: () => read(MODEL), // "" = the server's default
    setApiKey: (value: string) => write(KEY, value.trim()),
    setModel: (value: string) => write(MODEL, value),
    validKey: (value: string) => KEY_FORMAT.test(value),
    failure: () => read(FAILURE), // "" = no simulated failure
    failureTool: () => read(FAILURE_TOOL),
    setFailure(kind: string, tool = "") {
      write(FAILURE, kind);
      write(FAILURE_TOOL, tool);
    },
    simulationHeaders, // for unpaid requests that can be made to fail; never holds the key
    clear,
    // Call with the logged-in user: values of another user are dropped
    claim(userId: number) {
      if (read(OWNER) === String(userId)) return;
      clear();
      write(OWNER, String(userId));
    },
    // For paid requests only
    headers(): Record<string, string> {
      const headers = simulationHeaders();
      const model = read(MODEL);
      const key = read(KEY);
      if (model) headers["X-NextRole-Model"] = model;
      if (key) {
        // fetch() would fail on some characters with a misleading error
        if (!KEY_FORMAT.test(key)) {
          throw new Error("Your API key has an invalid format. Check it under AI settings.");
        }
        headers["X-OpenRouter-Key"] = key;
      }
      return headers;
    },
    subscribe(listener: () => void) {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },
  };
}
