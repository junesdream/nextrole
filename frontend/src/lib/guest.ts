import { useSyncExternalStore } from "react";

import { createGuestStore } from "@/lib/guest-store";

const store = createGuestStore(() => window.sessionStorage);

export const setGuest = store.set;

export function useGuest(): boolean {
  return useSyncExternalStore(store.subscribe, store.read, () => false);
}
