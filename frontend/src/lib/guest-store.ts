// "Continue as guest": only a flag in this tab. It gives no access to anything on
// the server. No imports, so that `node --test` can load this file.

const KEY = "nextrole.guest";

type Storage = {
  getItem: (key: string) => string | null;
  setItem: (key: string, value: string) => void;
  removeItem: (key: string) => void;
};

export function createGuestStore(storage: () => Storage) {
  // Used when the browser blocks sessionStorage
  let fallback = false;
  const listeners = new Set<() => void>();

  return {
    read(): boolean {
      try {
        return storage().getItem(KEY) === "1";
      } catch {
        return fallback;
      }
    },
    set(guest: boolean) {
      fallback = guest;
      try {
        if (guest) storage().setItem(KEY, "1");
        else storage().removeItem(KEY);
      } catch {
        // The choice then only lasts until the page is reloaded
      }
      listeners.forEach((listener) => listener());
    },
    subscribe(listener: () => void) {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },
  };
}
