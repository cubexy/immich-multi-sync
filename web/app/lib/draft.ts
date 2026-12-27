import type { Chosen } from "~/components/SyncForm";

export type Draft = {
  name: string;
  renamed: boolean;
  interval: number;
  mirror: boolean;
  until: string | null;
  members: Chosen[];
  link?: string;
};

const key = (path: string) => `draft ${path}`;

export const readDraft = (path: string): Draft | null => JSON.parse(sessionStorage.getItem(key(path)) ?? "null");
export const saveDraft = (path: string, draft: Draft) => sessionStorage.setItem(key(path), JSON.stringify(draft));
export const dropDraft = (path: string) => sessionStorage.removeItem(key(path));
