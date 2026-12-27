import { mdiCheckCircle, mdiClose, mdiEyeOutline, mdiMagnify, mdiPlus, mdiRefresh } from "@mdi/js";
import { useEffect, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { loadAlbums, useAlbums, useServers } from "~/api/servers";
import type { Album, Server } from "~/api/types";
import { parseAlbumLink, serversAt } from "~/lib/albumLink";
import { fold, photos } from "~/lib/text";
import { Button, IconButton } from "~/ui/Button";
import { FieldError } from "~/ui/Field";
import { Icon } from "~/ui/Icon";
import { Modal } from "~/ui/Modal";
import { Spinner } from "~/ui/Spinner";
import { cn, inputContainer, inputField } from "~/ui/styles";
import { Cover } from "./Cover";
import type { Chosen } from "./SyncForm";

type Props = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  initialQuery?: string;
  chosen: Chosen[];
  onPick: (server: Server, album: Album) => void;
  onAddServer: (link?: string) => void;
};

export function AlbumPicker(props: Props) {
  return (
    <Modal open={props.open} onOpenChange={props.onOpenChange} title="Choose an album" size="large" bare>
      <Picker {...props} />
    </Modal>
  );
}

function Picker({ initialQuery = "", chosen, onPick, onAddServer }: Props) {
  const { data: servers, error } = useServers();
  const albums = useAlbums();
  const [query, setQuery] = useState(initialQuery);
  const [active, setActive] = useState("");
  const list = useRef<HTMLDivElement>(null);
  const search = useRef<HTMLInputElement>(null);
  const ids = servers?.map(({ id }) => id).join();

  useEffect(
    () =>
      ids
        ?.split(",")
        .filter(Boolean)
        .forEach((id) => void loadAlbums(Number(id))),
    [ids]
  );

  const link = useMemo(() => parseAlbumLink(query), [query]);
  const linked = link && servers ? serversAt(servers, link) : [];
  const words = fold(query).split(/\s+/).filter(Boolean);
  const isChosen = (album: Album) => chosen.some(({ album_id }) => album_id === album.id);
  const isUsed = (server: Server) => chosen.some(({ server_id }) => server_id === server.id);
  const isTwin = (album: Album) =>
    !isChosen(album) && chosen.some(({ album_name }) => fold(album_name) === fold(album.name));
  // likely matches first
  const groups = (servers ?? [])
    .toSorted((a, b) => Number(isUsed(a)) - Number(isUsed(b)))
    .map((server) => {
      const { data, ...state } = albums[server.id] ?? { loading: true };
      const shown = data
        ?.filter((album) =>
          link ? album.id === link.albumId : words.every((word) => fold(`${album.name} ${server.name}`).includes(word))
        )
        .toSorted((a, b) => Number(isTwin(b)) - Number(isTwin(a)));
      return { server, ...state, total: data?.length ?? 0, shown };
    });
  const found = groups.flatMap(({ server, shown }) =>
    (shown ?? []).filter((album) => !isChosen(album)).map((album) => ({ server, album }))
  );
  const loading = !servers || groups.some((group) => group.loading);
  const only = !loading && found.length === 1 ? found[0] : undefined;

  useEffect(() => {
    if (link?.albumId && only) onPick(only.server, only.album);
  }, [link?.albumId, only?.album.id]);

  const searching = !!link || words.length > 0;
  const visible = groups.filter(({ shown, server, error, loading }) =>
    link ? shown?.length || linked.includes(server) : shown?.length || !searching || error || loading
  );
  const first = visible.flatMap(({ server, shown }) => (shown ?? []).map((album) => `${server.id} ${album.id}`));
  const tabStop = first.includes(active) ? active : first[0];

  const move = (event: KeyboardEvent) => {
    const items = [...(list.current?.querySelectorAll<HTMLElement>("[data-album]") ?? [])];
    const next = neighbour(items, items.indexOf(document.activeElement as HTMLElement), event.key);
    if (!next) return;
    event.preventDefault();
    if (next === "search") search.current?.focus();
    else next.focus();
  };

  return (
    <>
      <div className="border-b border-gray-200 px-4 py-3 sm:px-5 dark:border-white/10">
        <div className={inputContainer()}>
          <Icon icon={mdiMagnify} size="1.5rem" className="ms-3" />
          <input
            ref={search}
            type="search"
            aria-label="Search or paste an album link"
            placeholder="Search or paste an album link"
            autoComplete="off"
            enterKeyHint="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "ArrowDown") move(event);
              if (event.key === "Enter" && only) onPick(only.server, only.album);
            }}
            className={cn(inputField, "px-3 [&::-webkit-search-cancel-button]:hidden")}
          />
          {query && (
            <IconButton icon={mdiClose} label="Clear" onClick={() => (setQuery(""), search.current?.focus())} />
          )}
        </div>
      </div>
      <div
        ref={list}
        onKeyDown={move}
        className="flex grow flex-col gap-8 overflow-y-auto overscroll-contain p-4 sm:p-5"
      >
        {error && !servers && <FieldError>{error}</FieldError>}
        {link && !link.albumId ? (
          <Note>
            This is a public link and it only shows the photos. Open the album in Immich yourself and copy the address
            from there.
          </Note>
        ) : link && servers && !loading && !linked.length && !groups.some(({ shown }) => shown?.length) ? (
          <Note
            action={
              <Button leadingIcon={mdiPlus} onClick={() => onAddServer(query.trim())}>
                Add this server
              </Button>
            }
          >
            <strong className="wrap-anywhere">{link.host}</strong> is not one of your servers yet. Add it and the album
            is chosen for you.
          </Note>
        ) : (
          <>
            {visible.map(({ server, shown, total, loading, error }) => (
              <section key={server.id} aria-label={server.name} className="flex flex-col gap-3">
                <h3 className="sticky -top-4 z-10 -my-1.5 bg-light py-1.5 text-lg font-semibold wrap-anywhere sm:-top-5 dark:bg-subtle">
                  {server.name}
                </h3>
                {error ? (
                  <Note action={<Reload server={server} loading={loading} />}>
                    <FieldError>{error}</FieldError>
                  </Note>
                ) : !shown ? (
                  <Skeleton />
                ) : (
                  <>
                    {shown.length > 0 && (
                      <div className={grid}>
                        {shown.map((album) => {
                          const id = `${server.id} ${album.id}`;
                          return (
                            <AlbumTile
                              key={id}
                              server={server}
                              album={album}
                              chosen={isChosen(album)}
                              tabIndex={id === tabStop ? 0 : -1}
                              onFocus={() => setActive(id)}
                              onClick={() => onPick(server, album)}
                            />
                          );
                        })}
                      </div>
                    )}
                    {(!searching || (link && !shown.length)) && (
                      <Note action={<Reload server={server} loading={loading} />}>
                        {link
                          ? "This album is not shared with the sync user yet."
                          : total
                            ? "Album missing?"
                            : "No album is shared yet."}{" "}
                        In Immich, share it with <strong className="wrap-anywhere">{server.user_name}</strong> (
                        <span className="wrap-anywhere">{server.user_email}</span>) as Editor, then reload.
                      </Note>
                    )}
                  </>
                )}
              </section>
            ))}
            {searching && !visible.length && <p>No album matches this search.</p>}
            {!searching && servers && (
              <Button variant="ghost" leadingIcon={mdiPlus} className="-mt-2 self-start" onClick={() => onAddServer()}>
                Add another server
              </Button>
            )}
          </>
        )}
      </div>
    </>
  );
}

const grid = "grid grid-cols-2 gap-x-3 gap-y-4 min-[420px]:grid-cols-3 sm:gap-x-4 md:grid-cols-4";

function Skeleton() {
  return (
    <div className={grid} aria-busy="true" aria-label="Loading">
      {[0, 1, 2, 3].map((index) => (
        <div key={index} className="mb-12 aspect-square animate-pulse rounded-2xl bg-light-200" />
      ))}
    </div>
  );
}

const Note = ({ children, action }: { children: ReactNode; action?: ReactNode }) => (
  <div className="flex flex-col items-start gap-3 sm:flex-row sm:items-center sm:justify-between sm:gap-6">
    <div className="min-w-0">{children}</div>
    {action}
  </div>
);

const Reload = ({ server, loading }: { server: Server; loading?: boolean }) => (
  <Button variant="tonal" leadingIcon={mdiRefresh} loading={loading} onClick={() => loadAlbums(server.id)}>
    Reload
  </Button>
);

type TileProps = {
  server: Server;
  album: Album;
  chosen: boolean;
  tabIndex: number;
  onFocus: () => void;
  onClick: () => void;
};

function AlbumTile({ server, album, chosen, onClick, ...props }: TileProps) {
  return (
    <button
      type="button"
      data-album
      aria-disabled={chosen}
      onClick={() => !chosen && onClick()}
      {...props}
      className="group flex flex-col gap-2 rounded-2xl text-start outline-offset-4 outline-primary focus-visible:outline-2 aria-disabled:cursor-default"
    >
      <div className="relative w-full">
        <Cover
          serverId={server.id}
          assetId={album.cover_asset_id}
          className={cn("transition-opacity", chosen ? "opacity-40" : "group-hover:opacity-85")}
        />
        {chosen && (
          <Icon
            icon={mdiCheckCircle}
            size="2.5rem"
            className="absolute inset-0 m-auto text-primary"
            label="Already chosen"
          />
        )}
        {!album.can_edit && (
          <span className="absolute start-2 bottom-2 flex items-center gap-1 rounded-lg bg-black/70 px-2 py-1 text-sm font-medium text-white">
            <Icon icon={mdiEyeOutline} size="1rem" />
            Only sends
          </span>
        )}
      </div>
      <span className="leading-snug">
        <span className="line-clamp-2 font-medium wrap-anywhere">{album.name}</span>
        {photos(album.asset_count)}
      </span>
    </button>
  );
}

function neighbour(items: HTMLElement[], index: number, key: string): HTMLElement | "search" | undefined {
  if (key === "Home") return items[0];
  if (key === "End") return items.at(-1);
  if (index < 0) return key === "ArrowDown" ? items[0] : undefined;
  if (key === "ArrowLeft") return items[index - 1];
  if (key === "ArrowRight") return items[index + 1];
  if (key !== "ArrowUp" && key !== "ArrowDown") return;
  const from = items[index].getBoundingClientRect();
  const down = key === "ArrowDown";
  const others = down ? items.slice(index + 1) : items.slice(0, index).reverse();
  const row = others.find((item) => Math.abs(item.getBoundingClientRect().top - from.top) > 20);
  if (!row) return down ? undefined : "search";
  const top = row.getBoundingClientRect().top;
  return others
    .filter((item) => Math.abs(item.getBoundingClientRect().top - top) < 20)
    .toSorted(
      (a, b) =>
        Math.abs(a.getBoundingClientRect().left - from.left) - Math.abs(b.getBoundingClientRect().left - from.left)
    )[0];
}
