// "My memory" endpoints. The server takes the user from the session cookie.
import { postJson, request } from "@/lib/api";

// users.MEMORY_KEYS in the backend
export const MEMORY_KEYS = [
  "language",
  "answer_length",
  "target_role",
  "note",
  "cv",
] as const;

export type MemoryKey = (typeof MEMORY_KEYS)[number];

export type Memory = {
  id: number;
  key: MemoryKey;
  value: string;
  source: string; // "chat", "profile" or "memory page"
  updated_at: string; // ISO time
};

export type MemoryList = { items: Memory[] };

export const memoryApi = {
  list: () => request<MemoryList>("/memory"),
  save: (key: MemoryKey, value: string) =>
    postJson<MemoryList>(`/memory/${key}`, { value }, "PUT"),
  remove: (id: number) =>
    request<MemoryList>(`/memory/${id}`, { method: "DELETE" }),
  removeAll: () =>
    request<MemoryList & { deleted: number }>("/memory", { method: "DELETE" }),
};
