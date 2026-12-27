// stands in for the backend: npm run mock, then npm run dev
import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import { extname, join, normalize } from "node:path";
import { permissions } from "../app/lib/permissions.ts";
import { photo } from "./photos.ts";
import { code, createState, type State } from "./state.ts";
import type { MockSync } from "./types.ts";

const port = Number(process.env.PORT ?? 8080);
const build = join(import.meta.dirname, "../build/client");
const states = new Map<string, State>();

class Fail extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

const out = ({ runs, ...sync }: MockSync) => {
  const { issues: _, ...last_run } = runs[0] ?? {};
  return { ...sync, last_run: runs.length ? last_run : null };
};

const publish = (state: State, sync: MockSync) => state.listeners.forEach((send) => send("sync", out(sync)));

function finish(state: State, sync: MockSync, status: string, added: number) {
  clearInterval(state.timers.get(sync.id));
  state.timers.delete(sync.id);
  const now = new Date().toISOString();
  sync.progress = null;
  sync.last_checked_at = now;
  sync.next_run_at = sync.enabled ? new Date(Date.now() + sync.interval_minutes * 60_000).toISOString() : null;
  sync.members.forEach((member) => (member.error = null));
  if (added || status !== "success")
    sync.runs.unshift({
      id: state.nextId++,
      status,
      started_at: now,
      finished_at: now,
      added,
      removed: 0,
      failed: 0,
      error: null,
      issues: []
    });
  publish(state, sync);
}

function start(state: State, sync: MockSync, total = 24) {
  if (sync.progress) return;
  sync.progress = { phase: "comparing", done: 0, total: 0, bytes_done: 0, current: null };
  publish(state, sync);
  let tick = 0;
  state.timers.set(
    sync.id,
    setInterval(() => {
      if (++tick < 4) return;
      const done = Math.min((tick - 4) * Math.ceil(total / 12), total);
      sync.progress = { phase: "copying", done, total, bytes_done: done * 4e6, current: `IMG_${2000 + done}.HEIC` };
      if (done >= total) finish(state, sync, "success", total);
      else publish(state, sync);
    }, 350)
  );
}

function stop(state: State, sync: MockSync) {
  if (sync.progress) finish(state, sync, "cancelled", sync.progress.done);
}

function validate(state: State, members: { server_id: number; album_id: string; mode: string }[]) {
  const keys = members.map(({ server_id, album_id }) => `${server_id} ${album_id}`);
  if (new Set(keys).size < keys.length) throw new Fail(422, "The same album is chosen twice");
  if (members.every(({ mode }) => mode === "send")) throw new Fail(422, "No album receives photos");
  if (members.every(({ mode }) => mode === "receive")) throw new Fail(422, "No album sends photos");
  return members.map(({ server_id, album_id, mode }) => {
    const server = state.servers.find(({ id }) => id === server_id);
    const album = state.albums[server_id]?.find(({ id }) => id === album_id);
    if (!server || !album) throw new Fail(422, "This album does not exist any more");
    if (!album.can_edit && mode !== "send") throw new Fail(422, `${album.name} can only send`);
    return { server, album, mode };
  });
}

const toMembers = (state: State, body: any) =>
  validate(state, body.members).map(({ server, album, mode }) => ({
    id: state.nextId++,
    server_id: server.id,
    server_name: server.name,
    album_id: album.id,
    album_name: album.name,
    album_url: `${server.url}/albums/${album.id}`,
    cover_asset_id: album.cover_asset_id,
    asset_count: album.asset_count,
    mode: mode as "both",
    error: null
  }));

function check(body: any) {
  const url = new URL(/^https?:/.test(body.url) ? body.url : `https://${body.url}`);
  if (url.hostname.startsWith("offline")) throw new Fail(424, `${url.host} does not answer. Is the address right?`);
  if (body.api_key === "wrong") throw new Fail(424, "The API key was rejected. Copy it from Immich again.");
  return {
    url: url.origin,
    version: "4.0.1",
    user_name: "Sync",
    user_email: `sync@${url.hostname}`,
    missing_permissions: body.api_key === "few" ? permissions.slice(4, 7) : []
  };
}

const qr = () => {
  let path = "";
  for (let y = 0; y < 29; y++)
    for (let x = 0; x < 29; x++) {
      const corner = [
        [3, 3],
        [25, 3],
        [3, 25]
      ].find(([cx, cy]) => Math.max(Math.abs(x - cx), Math.abs(y - cy)) < 5);
      const distance = corner && Math.max(Math.abs(x - corner[0]), Math.abs(y - corner[1]));
      if (distance === undefined ? (x * 7 + y * 13 + x * y) % 5 < 2 : [0, 1, 3].includes(distance))
        path += `M${x} ${y}h1v1h-1z`;
    }
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 29 29"><path d="${path}"/></svg>`;
};
const totp = () => ({ secret: "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP", qr_svg: qr() });

function login(state: State, body: any, status = 403) {
  if (body.password !== state.password || body.code !== code)
    throw new Fail(status, "The password or the code is not right");
}

type Handler = (context: { state: State; body: any; ids: number[] }) => unknown;

const find = (state: State, id: number) => {
  const sync = state.syncs.find((item) => item.id === id);
  if (!sync) throw new Fail(404, "This sync does not exist any more");
  return sync;
};

const routes: Record<string, Handler> = {
  "GET /auth/state": ({ state }) => ({
    setup_required: state.setup,
    authenticated: state.authenticated,
    version: "0.1.0"
  }),
  "POST /auth/setup/totp": totp,
  "POST /auth/setup": ({ state, body }) => {
    if (body.code !== code) throw new Fail(403, "This code is not right, take the current one from the app");
    Object.assign(state, { setup: false, authenticated: true, password: body.password });
  },
  "POST /auth/login": ({ state, body }) => {
    login(state, body, 401);
    state.authenticated = true;
  },
  "POST /auth/logout": ({ state }) => void (state.authenticated = false),
  "POST /auth/password": ({ state, body }) => {
    login(state, body);
    state.password = body.new_password;
  },
  "POST /auth/totp": ({ state, body }) => {
    login(state, body);
    return totp();
  },
  "POST /auth/totp/confirm": ({ body }) => {
    if (body.code !== code) throw new Fail(403, "This code is not right, take the current one from the app");
  },
  "GET /servers": ({ state }) =>
    state.servers.map((server) => ({
      ...server,
      sync_count: state.syncs.filter(({ members }) => members.some(({ server_id }) => server_id === server.id)).length
    })),
  "POST /servers/check": ({ body }) => check(body),
  "POST /servers": ({ state, body }) => {
    const { missing_permissions, ...checked } = check(body);
    if (missing_permissions.length)
      throw new Fail(422, `The API key needs these permissions too: ${missing_permissions.join(", ")}`);
    const twin = state.servers.find(({ url, user_name }) => url === checked.url && user_name === checked.user_name);
    if (twin) throw new Fail(409, `This account is already added as ${twin.name}`);
    const id = [1, 2, 3, 4].find((id) => !state.servers.some((server) => server.id === id)) ?? state.nextId++;
    const server = { id, name: body.name, ...checked, error: null, sync_count: 0 };
    state.servers.push(server);
    state.albums[id] ??= [];
    return server;
  },
  "PATCH /servers/:id": ({ state, body, ids }) => {
    const server = state.servers.find(({ id }) => id === ids[0])!;
    if (body.url && new URL(body.url).origin !== new URL(server.url).origin && !body.api_key)
      throw new Fail(422, "Enter the API key again, because the address changed");
    if (body.api_key) Object.assign(server, check(body), { error: null });
    server.name = body.name ?? server.name;
    server.url = body.url ?? server.url;
    return server;
  },
  "DELETE /servers/:id": ({ state, ids }) => {
    state.servers = state.servers.filter(({ id }) => id !== ids[0]);
  },
  "GET /servers/:id/albums": ({ state, ids }) => {
    const server = state.servers.find(({ id }) => id === ids[0])!;
    if (server.error) throw new Fail(424, server.error);
    return state.albums[ids[0]];
  },
  "GET /syncs": ({ state }) => state.syncs.map(out),
  "POST /syncs": ({ state, body }) => {
    const sync: MockSync = {
      id: state.nextId++,
      name: body.name,
      enabled: true,
      interval_minutes: body.interval_minutes,
      mirror_removals: body.mirror_removals,
      mirror_until: body.mirror_until,
      last_checked_at: null,
      next_run_at: null,
      members: toMembers(state, body),
      progress: null,
      runs: []
    };
    state.syncs.push(sync);
    start(state, sync, 312);
    return out(sync);
  },
  "POST /syncs/preview": ({ state, body }) => {
    const members = validate(state, body.members);
    const sum = (list: typeof members) =>
      list.filter(({ mode }) => mode !== "receive").reduce((sum, { album }) => sum + (album.asset_count % 1000), 0);
    return {
      members: members.map((member) => ({
        server_id: member.server.id,
        album_id: member.album.id,
        asset_count: member.album.asset_count,
        will_receive: member.mode === "send" ? 0 : sum(members.filter((other) => other !== member))
      }))
    };
  },
  "GET /syncs/:id": ({ state, ids }) => out(find(state, ids[0])),
  "PATCH /syncs/:id": ({ state, body, ids }) => {
    const sync = find(state, ids[0]);
    const { members, ...rest } = body;
    if (members) {
      const before = JSON.stringify(sync.members.map(({ album_id, mode }) => [album_id, mode]));
      if (before !== JSON.stringify(members.map(({ album_id, mode }: any) => [album_id, mode]))) stop(state, sync);
      sync.members = toMembers(state, body);
    }
    if (rest.enabled === false) {
      sync.enabled = false;
      stop(state, sync);
      sync.next_run_at = null;
    }
    Object.assign(sync, rest);
    if (rest.enabled) start(state, sync);
    publish(state, sync);
    return out(sync);
  },
  "DELETE /syncs/:id": ({ state, ids }) => {
    stop(state, find(state, ids[0]));
    state.syncs = state.syncs.filter(({ id }) => id !== ids[0]);
    state.listeners.forEach((send) => send("removed", { id: ids[0] }));
  },
  "POST /syncs/:id/run": ({ state, ids }) => start(state, find(state, ids[0])),
  "POST /syncs/:id/stop": ({ state, ids }) => stop(state, find(state, ids[0])),
  "GET /syncs/:id/runs": ({ state, ids }) => find(state, ids[0]).runs.map(({ issues: _, ...run }) => run),
  "GET /syncs/:id/runs/:id": ({ state, ids }) => find(state, ids[0]).runs.find(({ id }) => id === ids[1])
};

async function handleApi(request: IncomingMessage, response: ServerResponse, path: string) {
  const scenario = path.match(/^\/mock\/(\w+)$/)?.[1];
  if (scenario) {
    const key = `${scenario}.${Math.random().toString(36).slice(2)}`;
    response.writeHead(302, { "Set-Cookie": `mock=${key}; Path=/`, Location: "/" });
    return response.end();
  }

  const key = request.headers.cookie?.match(/mock=([\w.]+)/)?.[1] ?? "full.default";
  if (!states.has(key)) states.set(key, createState(key.split(".")[0]));
  const state = states.get(key)!;

  const thumbnail = path.match(/^\/servers\/\d+\/assets\/0*(\d+)-.*\/thumbnail$/);
  if (thumbnail) {
    response.writeHead(200, { "Content-Type": "image/svg+xml", "Cache-Control": "private, max-age=86400" });
    return response.end(photo(Number(thumbnail[1])));
  }
  if (!state.authenticated && !path.startsWith("/auth/")) throw new Fail(401, "Please sign in");

  if (path === "/events") {
    response.writeHead(200, { "Content-Type": "text/event-stream", "Cache-Control": "no-store" });
    const send = (event: string, data: unknown) => response.write(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`);
    state.syncs.forEach((sync) => send("sync", out(sync)));
    if (!state.syncs.length) response.write(": ping\n\n");
    state.listeners.add(send);
    const slow = setInterval(() => {
      const sync = state.syncs.find(({ id, progress }) => progress && !state.timers.has(id));
      if (!sync?.progress) return;
      sync.progress.done = Math.min(sync.progress.done + 3, sync.progress.total - 1);
      sync.progress.current = `IMG_${sync.progress.done}.HEIC`;
      publish(state, sync);
    }, 1000);
    request.on("close", () => {
      clearInterval(slow);
      state.listeners.delete(send);
    });
    return;
  }

  let text = "";
  for await (const chunk of request) text += chunk;
  const ids: number[] = [];
  const pattern = path.replace(/\/(\d+)(?=\/|$)/g, (_, id) => (ids.push(Number(id)), "/:id"));
  const handler = routes[`${request.method} ${pattern}`];
  if (!handler) throw new Fail(404, "Not found");
  await new Promise((resolve) => setTimeout(resolve, 150));
  const result = handler({ state, body: text ? JSON.parse(text) : {}, ids });
  if (result === undefined) return response.writeHead(204).end();
  response.writeHead(200, { "Content-Type": "application/json" });
  response.end(JSON.stringify(result));
}

const types: Record<string, string> = {
  ".js": "text/javascript",
  ".css": "text/css",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".woff2": "font/woff2",
  ".webmanifest": "application/manifest+json"
};

function serveBuild(response: ServerResponse, path: string) {
  const file = join(build, normalize(path));
  if (extname(file) && existsSync(file)) {
    response.writeHead(200, { "Content-Type": types[extname(file)] ?? "application/octet-stream" });
    return response.end(readFileSync(file));
  }
  const html = readFileSync(join(build, "index.html"), "utf8");
  const hashes = [...html.matchAll(/<script(?![^>]*\ssrc=)[^>]*>([\s\S]*?)<\/script>/g)].map(
    ([, script]) => `'sha256-${createHash("sha256").update(script).digest("base64")}'`
  );
  response.writeHead(200, {
    "Content-Type": "text/html",
    "Content-Security-Policy": `default-src 'self'; script-src 'self' ${hashes.join(" ")}; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'`
  });
  response.end(html);
}

createServer(async (request, response) => {
  const { pathname } = new URL(request.url!, "http://localhost");
  try {
    if (pathname.startsWith("/api/")) await handleApi(request, response, pathname.slice(4));
    else serveBuild(response, pathname);
  } catch (error) {
    const status = error instanceof Fail ? error.status : 500;
    if (status === 500) console.error(error);
    response.writeHead(status, { "Content-Type": "application/json" });
    response.end(JSON.stringify({ detail: error instanceof Fail ? error.message : "Something went wrong" }));
  }
}).listen(port, "127.0.0.1", () => console.log(`Mock on http://127.0.0.1:${port}`));
