import { useEffect } from "react";
import { toast } from "~/ui/Toast";
import { createStore, type Resource } from "~/lib/store";
import { api, errorText } from "./client";
import type { Sync } from "./types";

const confirmed = createStore<Resource<Sync[]>>({});
const pending = createStore<Record<number, Partial<Sync>>>({});
const offline = createStore(false);

export const useOffline = offline.use;

export function useSyncs(): Resource<Sync[]> {
  const { data, error } = confirmed.use();
  const changes = pending.use();
  return {
    data: data
      ?.map((sync) => ({ ...sync, ...changes[sync.id] }))
      .toSorted((a, b) => a.name.localeCompare(b.name) || a.id - b.id),
    error
  };
}

export const putSync = (sync: Sync) => {
  const data = confirmed.get().data ?? [];
  const known = data.some(({ id }) => id === sync.id);
  confirmed.set({ data: known ? data.map((old) => (old.id === sync.id ? sync : old)) : [...data, sync] });
};

export const dropSync = (id: number) => confirmed.set({ data: confirmed.get().data?.filter((sync) => sync.id !== id) });

export async function loadSyncs() {
  try {
    confirmed.set({ data: await api.syncs() });
  } catch (error) {
    confirmed.set({ ...confirmed.get(), error: errorText(error) });
  }
}

export const clearSyncs = () => confirmed.set({});

const setPending = (id: number, change?: Partial<Sync>) => {
  const { [id]: _, ...rest } = pending.get();
  pending.set(change ? { ...rest, [id]: change } : rest);
};

async function change(id: number, guess: Partial<Sync>, action: () => Promise<Sync>) {
  setPending(id, guess);
  try {
    putSync(await action());
  } catch (error) {
    toast.error(errorText(error));
  } finally {
    setPending(id);
  }
}

const comparing = { phase: "comparing", done: 0, total: 0, bytes_done: 0, current: null } as const;

export const pauseSync = (id: number) =>
  change(id, { enabled: false, progress: null, next_run_at: null }, () => api.editSync(id, { enabled: false }));
export const resumeSync = (id: number) =>
  change(id, { enabled: true, progress: comparing }, () => api.editSync(id, { enabled: true }));
export const runSync = (id: number) =>
  change(id, { progress: comparing }, () => api.runSync(id).then(() => api.sync(id)));

export async function stopSync(id: number) {
  try {
    await api.stopSync(id);
    await loadSyncs();
  } catch (error) {
    toast.error(errorText(error));
  }
}

export function useLiveSyncs() {
  useEffect(() => {
    let events: EventSource;
    let retry: ReturnType<typeof setTimeout>;
    let warn: ReturnType<typeof setTimeout> | undefined;

    const connect = () => {
      clearTimeout(retry);
      events?.close();
      void loadSyncs();
      events = new EventSource("/api/events");
      events.onopen = () => {
        clearTimeout(warn);
        warn = undefined;
        if (offline.get()) void loadSyncs();
        offline.set(false);
      };
      events.addEventListener("sync", (event) => putSync(JSON.parse(event.data)));
      events.addEventListener("removed", (event) => dropSync(JSON.parse(event.data).id));
      events.onerror = () => {
        warn ??= setTimeout(() => offline.set(true), 4000);
        events.close();
        retry = setTimeout(connect, 3000);
      };
    };
    // phones freeze background tabs
    const wake = () => document.visibilityState === "visible" && events.readyState !== EventSource.OPEN && connect();

    connect();
    document.addEventListener("visibilitychange", wake);
    return () => {
      clearTimeout(retry);
      clearTimeout(warn);
      events.close();
      document.removeEventListener("visibilitychange", wake);
    };
  }, []);
}
