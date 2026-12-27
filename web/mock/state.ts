import type { Album, IssueLike, MockSync, Server } from "./types.ts";

const minutes = (count: number) => new Date(Date.now() + count * 60_000).toISOString();
const uuid = (number: number) => `${String(number).padStart(8, "0")}-1f2e-4c3b-9a8d-7e6f5a4b3c2d`;

const album = (number: number, name: string, asset_count: number, can_edit = true, owner_name = "Max"): Album => ({
  id: uuid(number),
  name,
  owner_name,
  asset_count,
  cover_asset_id: asset_count ? uuid(number) : null,
  can_edit
});

const server = (id: number, name: string, url: string, user: string, version: string): Server => ({
  id,
  name,
  url,
  user_name: user,
  user_email: `${user.toLowerCase()}@${new URL(url).hostname}`,
  version,
  error: null,
  sync_count: 0
});

const servers = [
  server(1, "Home", "https://photos.home.example", "Sync", "4.0.1"),
  server(2, "Parents", "https://bilder.familie-müller.example", "Sync", "3.4.3"),
  server(3, "Anna", "https://photos.home.example", "Album-Bot", "4.0.1"),
  server(4, "Mountain hut", "http://192.168.178.40:2283", "Sync", "3.4.3")
];

const albums: Record<number, Album[]> = {
  1: [
    album(101, "Sommer in Südtirol", 312),
    album(102, "Familie", 12480),
    album(103, "Weihnachten bei Oma und Opa im Schwarzwald 2025", 86),
    album(110, "Hiking", 1240),
    album(105, "Garden", 57),
    album(106, "Hochzeit Anna & Jörg", 943, false, "Jörg"),
    album(107, "Kreta", 420),
    album(108, "New Year", 0)
  ],
  2: [
    album(201, "Sommer in Südtirol", 298),
    album(202, "Familie", 12480),
    album(203, "Weihnachten", 86),
    album(215, "Wandern", 1240),
    album(205, "Enkelkinder", 2310),
    album(206, "Kreta", 0)
  ],
  3: [album(301, "Familie", 12412), album(302, "Kreta 2026", 388), album(303, "Hochzeit", 1101)],
  4: [album(410, "Hiking", 1238), album(402, "Hut book", 164)]
};

const member = (
  id: number,
  server_id: number,
  index: number,
  mode: "both" | "send" | "receive" = "both",
  error: string | null = null
) => {
  const { name: server_name, url } = servers[server_id - 1];
  const { id: album_id, name: album_name, cover_asset_id, asset_count } = albums[server_id][index];
  return {
    id,
    server_id,
    server_name,
    album_id,
    album_name,
    album_url: `${url}/albums/${album_id}`,
    cover_asset_id,
    asset_count,
    mode,
    error
  };
};

const base = {
  enabled: true,
  interval_minutes: 15,
  mirror_removals: false,
  mirror_until: null as string | null,
  last_checked_at: minutes(-5),
  next_run_at: minutes(10),
  progress: null,
  runs: []
};

const run = (
  id: number,
  ago: number,
  status: string,
  added = 0,
  removed = 0,
  issues: IssueLike[] = [],
  error: string | null = null
) => ({
  id,
  status,
  started_at: minutes(-ago - 2),
  finished_at: minutes(-ago),
  added,
  removed,
  failed: issues.length,
  error,
  issues
});

const issues = [
  {
    server_name: "Parents",
    filename: "IMG_2031.HEIC",
    message: "This photo is in the trash of Sync. Restore it there and it is added with the next sync."
  },
  {
    server_name: "Parents",
    filename: "Panorama Seiser Alm bei Sonnenaufgang – bearbeitet.jpg",
    message: "The server has no space left for this photo."
  },
  {
    server_name: "Home",
    filename: "VID_20260714_182233.mp4",
    message: "The download was damaged twice and is tried again with the next sync."
  }
];

const syncs = (): MockSync[] => [
  {
    ...base,
    id: 1,
    name: "Sommer in Südtirol",
    members: [member(1, 1, 0), member(2, 2, 0)],
    runs: [
      run(4, 5, "success", 14),
      run(3, 180, "success", 3, 2),
      run(2, 1500, "cancelled", 120),
      run(1, 30000, "success", 175)
    ]
  },
  {
    ...base,
    id: 2,
    name: "Familie",
    interval_minutes: 60,
    members: [member(3, 1, 1), member(4, 2, 1), member(5, 3, 0, "receive")],
    progress: { phase: "copying", done: 4312, total: 12480, bytes_done: 18_000_000_000, current: "IMG_4312.HEIC" },
    last_checked_at: minutes(-90),
    runs: [run(9, 2000, "success", 41)]
  },
  {
    ...base,
    id: 3,
    name: "Weihnachten bei Oma und Opa im Schwarzwald 2025",
    members: [member(6, 1, 2, "send"), member(7, 2, 2, "receive")],
    runs: [run(12, 5, "partial", 9, 0, issues), run(11, 1450, "success", 77)]
  },
  {
    ...base,
    id: 4,
    name: "Hiking",
    members: [member(8, 1, 3), member(9, 2, 3), member(10, 4, 0, "both", "Mountain hut does not answer")],
    interval_minutes: 360,
    next_run_at: minutes(355),
    runs: [run(15, 5, "partial", 2, 0, [], "Mountain hut does not answer")]
  },
  {
    ...base,
    id: 5,
    name: "Hochzeit Anna & Jörg",
    enabled: false,
    next_run_at: null,
    last_checked_at: minutes(-60 * 24 * 12),
    members: [member(11, 1, 5, "send"), member(12, 3, 2)],
    runs: [run(18, 60 * 24 * 12, "success", 158)]
  },
  {
    ...base,
    id: 6,
    name: "Kreta",
    members: [member(13, 1, 6), member(14, 2, 5, "receive"), member(15, 3, 1)],
    last_checked_at: null,
    next_run_at: minutes(0.5)
  }
];

export const password = "correct horse battery";
export const code = "123456";

export type State = ReturnType<typeof createState>;

export function createState(scenario: string) {
  const count = scenario === "empty" || scenario === "setup" ? 0 : scenario === "one" ? 1 : scenario === "two" ? 2 : 4;
  return {
    setup: scenario === "setup",
    authenticated: scenario !== "setup" && scenario !== "login",
    password,
    servers: structuredClone(servers.slice(0, count)).map((item) => ({
      ...item,
      error: item.id === 4 ? "Mountain hut does not answer" : null
    })),
    albums: structuredClone(albums),
    syncs: scenario === "full" || scenario === "login" ? syncs() : [],
    listeners: new Set<(event: string, data: unknown) => void>(),
    timers: new Map<number, NodeJS.Timeout>(),
    nextId: 100
  };
}
