import { mdiOpenInNew, mdiSync } from "@mdi/js";
import type { ReactNode } from "react";
import type { Mode } from "~/api/types";
import { useBee } from "~/lib/beeSetting";
import { ExternalLink } from "~/ui/Button";
import { Icon } from "~/ui/Icon";
import { cn } from "~/ui/styles";
import { Bee, type Mood } from "./Bee";
import { Cover } from "./Cover";

export type FlowMember = {
  server_id: number;
  album_id: string;
  server_name: string;
  album_name: string;
  cover_asset_id: string | null;
  mode: Mode;
  album_url?: string;
  error?: string | null;
};

const spoken: Record<Mode, string> = { send: "only sends", both: "sends and receives", receive: "only receives" };

type Props<M extends FlowMember> = {
  members: M[];
  openable?: boolean;
  mood?: Mood;
  caption: (member: M) => ReactNode;
};

// all albums get the same width
function size(albums: number, arrow: boolean) {
  const start = arrow ? "3.5rem" : "0rem";
  return { flex: `${albums} 1 ${start}`, minWidth: `min(100%, ${albums} * 5rem + ${start})` };
}

// albums that sync both ways are joined, arrows only point one way
export function Flow<M extends FlowMember>({ members, openable, mood, caption }: Props<M>) {
  const bee = useBee();
  const groups = (["send", "both", "receive"] as const)
    .map((mode) => ({ mode, albums: members.filter((member) => member.mode === mode) }))
    .filter(({ albums }) => albums.length);
  return (
    <div className={cn("relative flex w-full flex-wrap gap-y-4", openable ? "[--cover:10rem]" : "[--cover:7.5rem]")}>
      {bee && mood && <Bee mood={mood} className="absolute end-12 bottom-full z-1 -mb-0.5" />}
      {groups.map(({ mode, albums }, index) => (
        <div key={mode} className="flex" style={size(albums.length, index > 0)}>
          {index > 0 && <Arrow />}
          <ul
            className={cn(
              "grid min-w-0 grow grid-cols-[repeat(auto-fit,minmax(4.5rem,1fr))] gap-y-4",
              mode === "both" ? "gap-x-0.75" : "gap-x-2"
            )}
          >
            {albums.map((album) => (
              <li
                key={`${album.server_id} ${album.album_id}`}
                className={cn("group/album relative", mode === "both" && "joined")}
              >
                {mode === "both" && (
                  <span className="absolute start-[-1.5px] top-[calc(var(--cover)/2)] z-1 grid size-10 -translate-1/2 place-items-center rounded-full bg-light-50 text-primary group-first/album:hidden dark:bg-light-100">
                    <Icon icon={mdiSync} />
                  </span>
                )}
                <Album member={album} openable={openable}>
                  {caption(album)}
                </Album>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}

function Album({ member, openable, children }: { member: FlowMember; openable?: boolean; children: ReactNode }) {
  const content = (
    <>
      <div className="relative">
        <Cover
          serverId={member.server_id}
          assetId={member.cover_asset_id}
          broken={!!member.error}
          large
          className="aspect-auto h-(--cover) group-[.joined:not(:first-child)]/album:rounded-s group-[.joined:not(:last-child)]/album:rounded-e"
        />
        {openable && (
          <span className="absolute end-1.5 bottom-1.5 rounded-lg bg-black/70 p-1.5 text-white">
            <Icon icon={mdiOpenInNew} size="1.125rem" label="Open in Immich" />
          </span>
        )}
      </div>
      <div className="min-w-0 group-[.joined:not(:first-child)]/album:ps-1">
        {children}
        <span className="sr-only">{spoken[member.mode]}</span>
      </div>
    </>
  );
  const className = "group flex flex-col gap-2";
  return openable ? (
    <ExternalLink href={member.album_url} className={cn(className, "rounded-2xl outline-offset-4")}>
      {content}
    </ExternalLink>
  ) : (
    <div className={className}>{content}</div>
  );
}

const Arrow = () => (
  <div aria-hidden className="grid h-(--cover) w-14 shrink-0 place-items-center text-primary">
    <svg viewBox="0 0 36 16" className="w-8">
      <path
        d="M2 8h32m-7-6 7 6-7 6"
        fill="none"
        stroke="currentColor"
        strokeWidth="2.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  </div>
);
