import type * as T from "./types";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number
  ) {
    super(message);
  }
}

export const errorText = (error: unknown) =>
  error instanceof ApiError ? error.message : "Something went wrong, please try again";

async function request<R>(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<R> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      signal,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body)
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError("Immich Multi Sync does not answer, check your connection", 0);
  }
  if (response.ok) {
    const text = await response.text();
    return (text ? JSON.parse(text) : undefined) as R;
  }
  if (response.status === 401 && path !== "/auth/login") window.dispatchEvent(new Event("signed-out"));
  const detail = await response.json().then(
    (data) => data.detail,
    () => null
  );
  throw new ApiError(typeof detail === "string" ? detail : "Something went wrong, please try again", response.status);
}

const get = <R>(path: string, signal?: AbortSignal) => request<R>("GET", path, undefined, signal);
const post = <R = void>(path: string, body?: unknown, signal?: AbortSignal) => request<R>("POST", path, body, signal);

export const api = {
  authState: () => get<T.AuthState>("/auth/state"),
  setupTotp: (password: string) => post<T.Totp>("/auth/setup/totp", { password }),
  setup: (password: string, code: string) => post("/auth/setup", { password, code }),
  login: (password: string, code: string) => post("/auth/login", { password, code }),
  logout: () => post("/auth/logout"),
  changePassword: (body: { password: string; code: string; new_password: string }) => post("/auth/password", body),
  replaceTotp: (password: string, code: string) => post<T.Totp>("/auth/totp", { password, code }),
  confirmTotp: (code: string) => post("/auth/totp/confirm", { code }),

  servers: () => get<T.Server[]>("/servers"),
  checkServer: (url: string, api_key: string, signal?: AbortSignal) =>
    post<T.ServerCheck>("/servers/check", { url, api_key }, signal),
  addServer: (body: { name: string; url: string; api_key: string }) => post<T.Server>("/servers", body),
  editServer: (id: number, body: { name?: string; url?: string; api_key?: string }) =>
    request<T.Server>("PATCH", `/servers/${id}`, body),
  removeServer: (id: number) => request<void>("DELETE", `/servers/${id}`),
  albums: (serverId: number) => get<T.Album[]>(`/servers/${serverId}/albums`),
  thumbnail: (serverId: number, assetId: string, size: "thumbnail" | "preview") =>
    `/api/servers/${serverId}/assets/${assetId}/thumbnail?size=${size}`,

  syncs: () => get<T.Sync[]>("/syncs"),
  sync: (id: number) => get<T.Sync>(`/syncs/${id}`),
  addSync: (body: T.SyncIn) => post<T.Sync>("/syncs", body),
  preview: (members: T.MemberIn[], signal?: AbortSignal) => post<T.Preview>("/syncs/preview", { members }, signal),
  editSync: (id: number, body: Partial<T.SyncIn> & { enabled?: boolean }) =>
    request<T.Sync>("PATCH", `/syncs/${id}`, body),
  removeSync: (id: number) => request<void>("DELETE", `/syncs/${id}`),
  runSync: (id: number) => post(`/syncs/${id}/run`),
  stopSync: (id: number) => post(`/syncs/${id}/stop`),
  runs: (id: number) => get<T.Run[]>(`/syncs/${id}/runs`),
  run: (id: number, runId: number) => get<T.RunDetail>(`/syncs/${id}/runs/${runId}`)
};
