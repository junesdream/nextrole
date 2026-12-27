import { useSyncExternalStore } from "react";

import { createAiStore } from "@/lib/ai-store";

export const aiStore = createAiStore(() => window.sessionStorage);

const none = () => "";

export const useModel = () =>
  useSyncExternalStore(aiStore.subscribe, aiStore.model, none);

export const useApiKey = () =>
  useSyncExternalStore(aiStore.subscribe, aiStore.apiKey, none);

export const useFailure = () =>
  useSyncExternalStore(aiStore.subscribe, aiStore.failure, none);

export const useFailureTool = () =>
  useSyncExternalStore(aiStore.subscribe, aiStore.failureTool, none);
