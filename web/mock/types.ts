import type { Issue, Run, Sync } from "../app/api/types.ts";

export type { Album, Server } from "../app/api/types.ts";
export type IssueLike = Issue;
export type MockSync = Omit<Sync, "last_run"> & { runs: (Omit<Run, "status"> & { status: string; issues: Issue[] })[] };
