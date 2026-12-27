export type Mode = "both" | "send" | "receive";
export type RunStatus = "running" | "success" | "partial" | "failed" | "cancelled";

export type AuthState = { setup_required: boolean; authenticated: boolean; version: string };
export type Totp = { secret: string; qr_svg: string };

export type ServerCheck = {
  url: string;
  version: string;
  user_name: string;
  user_email: string;
  missing_permissions: string[];
};

export type Server = {
  id: number;
  name: string;
  url: string;
  user_name: string;
  user_email: string;
  version: string;
  error: string | null;
  sync_count: number;
};

export type Album = {
  id: string;
  name: string;
  owner_name: string;
  asset_count: number;
  cover_asset_id: string | null;
  can_edit: boolean;
};

export type MemberIn = { server_id: number; album_id: string; mode: Mode };

export type SyncIn = {
  name: string;
  interval_minutes: number;
  mirror_removals: boolean;
  mirror_until: string | null;
  members: MemberIn[];
};

export type Member = MemberIn & {
  id: number;
  server_name: string;
  album_name: string;
  album_url: string;
  cover_asset_id: string | null;
  asset_count: number;
  error: string | null;
};

export type Progress = {
  phase: "comparing" | "copying" | "removing";
  done: number;
  total: number;
  bytes_done: number;
  current: string | null;
};

export type Run = {
  id: number;
  status: RunStatus;
  started_at: string;
  finished_at: string | null;
  added: number;
  removed: number;
  failed: number;
  error: string | null;
};

export type Issue = { server_name: string; filename: string; message: string };
export type RunDetail = Run & { issues: Issue[] };

export type Sync = {
  id: number;
  name: string;
  enabled: boolean;
  interval_minutes: number;
  mirror_removals: boolean;
  mirror_until: string | null;
  last_checked_at: string | null;
  next_run_at: string | null;
  members: Member[];
  last_run: Run | null;
  progress: Progress | null;
};

export type Preview = {
  members: { server_id: number; album_id: string; asset_count: number; will_receive: number }[];
};
