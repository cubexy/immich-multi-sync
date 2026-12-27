import { useEffect } from "react";
import { createStore, type Resource } from "~/lib/store";
import { api, errorText } from "./client";
import type { Album, Server } from "./types";

const servers = createStore<Resource<Server[]>>({});
const albums = createStore<Record<number, Resource<Album[]> & { loading?: boolean }>>({});

export async function loadServers() {
  try {
    servers.set({ data: await api.servers() });
  } catch (error) {
    servers.set({ ...servers.get(), error: errorText(error) });
  }
}

export function useServers() {
  useEffect(() => void loadServers(), []);
  return servers.use();
}

export async function loadAlbums(serverId: number) {
  const put = (change: Resource<Album[]> & { loading: boolean }) =>
    albums.set({ ...albums.get(), [serverId]: { ...albums.get()[serverId], ...change } });
  put({ loading: true });
  try {
    put({ data: await api.albums(serverId), error: undefined, loading: false });
  } catch (error) {
    put({ data: undefined, error: errorText(error), loading: false });
  }
}

export const useAlbums = albums.use;

export const clearServers = () => {
  servers.set({});
  albums.set({});
};
