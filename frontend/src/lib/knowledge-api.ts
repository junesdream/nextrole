// Knowledge base endpoints. Reading is public, the search needs a login.
import { postJson, request } from "@/lib/api";

export type Overview = {
  counts: Record<string, number>; // collection -> documents
  occupations: { occupation: string; ads: number }[];
  job_collections: string[]; // these can be filtered by occupation
  hybrid_default: boolean;
};

export type SearchRequest = {
  question: string;
  collection: string;
  compare: boolean;
  hybrid: boolean;
  occupation: string | null;
  k: number;
};

export type Hit = {
  label: string;
  url: string | null;
  score: number;
  preview: string;
  full_text: string | null;
};

export type SearchColumn = {
  name: string;
  language: string;
  language_name: string;
  english_query: string;
  variants: string[];
  hits: Hit[];
};

export type SearchResult = {
  question: string;
  hybrid: boolean;
  columns: SearchColumn[];
};

export const knowledgeApi = {
  overview: () => request<Overview>("/knowledge"),
  search: (body: SearchRequest) =>
    postJson<SearchResult>("/knowledge/search", body),
};
