import type { Server } from "~/api/types";
import { host } from "./text";

export type AlbumLink = { origin: string; host: string; albumId?: string };

// no albumId means a public share link
export function parseAlbumLink(text: string): AlbumLink | null {
  const input = text.trim();
  if (!/^(https?:\/\/|[\w.-]+(:\d+)?\/(albums|share|s)\/)/i.test(input)) return null;
  let url: URL;
  try {
    url = new URL(/^https?:/i.test(input) ? input : `https://${input}`);
  } catch {
    return null;
  }
  const album = url.pathname.match(/\/albums\/([0-9a-f-]{36})(\/|$)/i);
  if (album) return { origin: url.origin, host: url.host, albumId: album[1].toLowerCase() };
  if (/\/(share|s)\/[^/]+/.test(url.pathname)) return { origin: url.origin, host: url.host };
  return null;
}

export const serversAt = (servers: Server[], link: AlbumLink) =>
  servers.filter((server) => host(server.url) === link.host);
