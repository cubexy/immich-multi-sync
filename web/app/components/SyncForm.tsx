import { mdiClose, mdiPlus } from "@mdi/js";
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { useLocation, useNavigate } from "react-router";
import { api, errorText } from "~/api/client";
import { useAlbums, useServers } from "~/api/servers";
import type { Album, MemberIn, Preview, Server, SyncIn } from "~/api/types";
import { useBee } from "~/lib/beeSetting";
import { dropDraft, readDraft, saveDraft, type Draft } from "~/lib/draft";
import { fold, photos } from "~/lib/text";
import { endOfDay } from "~/lib/time";
import { Button, IconButton } from "~/ui/Button";
import { FieldError, Input } from "~/ui/Field";
import { Icon } from "~/ui/Icon";
import { Spinner } from "~/ui/Spinner";
import { Switch } from "~/ui/Switch";
import { cn } from "~/ui/styles";
import { AlbumPicker } from "./AlbumPicker";
import { Bee } from "./Bee";
import { Cover } from "./Cover";
import { EndInput, endValid } from "./EndInput";
import { Flow } from "./Flow";
import { IntervalInput, intervalValid } from "./IntervalInput";
import { LeaveGuard } from "./LeaveGuard";
import { ModeSelect } from "./ModeSelect";

export type Chosen = MemberIn & {
  server_name: string;
  album_name: string;
  cover_asset_id: string | null;
  asset_count: number;
  can_edit: boolean;
};

type Props = {
  initial: Draft;
  isNew?: boolean;
  onSubmit: (sync: SyncIn) => Promise<void>;
};

const keyOf = ({ server_id, album_id }: Omit<MemberIn, "mode">) => `${server_id} ${album_id}`;

const memberKey = (members: MemberIn[]) => members.map((member) => `${keyOf(member)} ${member.mode}`).join();

function suggestName(members: Chosen[]) {
  const names = members.map(({ album_name }) => album_name);
  const different = names.filter((name, index) => names.findIndex((other) => fold(other) === fold(name)) === index);
  return (different.length === 2 ? different.join(" and ") : (different[0] ?? "")).slice(0, 80);
}

function membersError(members: Chosen[]) {
  if (members.length < 2) return "Choose at least two albums";
  if (members.every(({ mode }) => mode === "send")) return "No album receives photos, so let at least one receive";
  if (members.every(({ mode }) => mode === "receive")) return "No album sends photos, so let at least one send";
  return null;
}

export function SyncForm({ initial, isNew, onSubmit }: Props) {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const bee = useBee() && isNew;
  const [draft, setDraft] = useState<Draft>(() => readDraft(pathname) ?? initial);
  const [picking, setPicking] = useState<string | null>(draft.link ?? null);
  const [showErrors, setShowErrors] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const top = useRef<HTMLDivElement>(null);
  const saved = useRef(false);

  const { interval, mirror, until } = draft;
  const albums = useAlbums();
  const { data: servers } = useServers();
  const members = draft.members.map((member) => {
    const album = albums[member.server_id]?.data?.find(({ id }) => id === member.album_id);
    return album ? { ...member, can_edit: album.can_edit } : member;
  });
  const name = draft.renamed ? draft.name : suggestName(members);
  const problem = membersError(members);
  const dirty = JSON.stringify({ ...draft, link: undefined }) !== JSON.stringify({ ...initial, link: undefined });
  const sameMembers = memberKey(members) === memberKey(initial.members);
  const update = (change: Partial<Draft>) => setDraft((draft) => ({ ...draft, ...change }));
  const updateMember = (key: string, change: Partial<Chosen>) =>
    update({ members: members.map((member) => (keyOf(member) === key ? { ...member, ...change } : member)) });

  // a login in between keeps the input
  useEffect(() => {
    const keep = () => saveDraft(pathname, draft);
    window.addEventListener("signed-out", keep);
    return () => window.removeEventListener("signed-out", keep);
  });

  const pick = (server: Server, album: Album) => {
    update({
      link: undefined,
      members: [
        ...members,
        {
          server_id: server.id,
          album_id: album.id,
          mode: album.can_edit ? "both" : "send",
          server_name: server.name,
          album_name: album.name,
          cover_asset_id: album.cover_asset_id,
          asset_count: album.asset_count,
          can_edit: album.can_edit
        }
      ]
    });
    setPicking(null);
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setShowErrors(true);
    if (problem) return top.current?.scrollIntoView({ block: "center" });
    if (!name.trim() || !intervalValid(interval) || (mirror && !endValid(until))) return;
    setSaving(true);
    setError(null);
    try {
      saved.current = true;
      await onSubmit({
        name: name.trim(),
        interval_minutes: interval,
        mirror_removals: mirror,
        mirror_until: mirror && until ? endOfDay(until).toISOString() : null,
        members: members.map(({ server_id, album_id, mode }) => ({ server_id, album_id, mode }))
      });
      dropDraft(pathname);
    } catch (error) {
      saved.current = false;
      setError(errorText(error));
      setSaving(false);
    }
  };

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-10">
      <Section title="Albums">
        <div ref={top} className="flex flex-col gap-3">
          {members.map((member) => (
            <MemberRow
              key={keyOf(member)}
              member={member}
              userName={servers?.find(({ id }) => id === member.server_id)?.user_name ?? "The sync user"}
              onChange={(change) => updateMember(keyOf(member), change)}
              onRemove={() => update({ members: members.filter((other) => other !== member) })}
            />
          ))}
          {members.length < 2 ? (
            ["Choose the first album", "Choose the second album"].slice(members.length).map((text) => (
              <button
                key={text}
                type="button"
                onClick={() => setPicking("")}
                className="flex min-h-20 items-center gap-4 rounded-2xl border-2 border-dashed border-primary/40 p-3 font-medium text-primary outline-offset-2 outline-primary transition-colors hover:bg-primary/10 focus-visible:outline-2"
              >
                <span className="grid size-14 place-items-center rounded-xl bg-primary/10">
                  <Icon icon={mdiPlus} size="1.75rem" />
                </span>
                {text}
              </button>
            ))
          ) : (
            <Button variant="ghost" leadingIcon={mdiPlus} className="self-start" onClick={() => setPicking("")}>
              Add another album
            </Button>
          )}
          {problem && (showErrors || members.length > 1) && <FieldError>{problem}</FieldError>}
        </div>
      </Section>

      <Input
        label="Name"
        value={name}
        maxLength={80}
        placeholder="Holidays"
        error={showErrors && members.length > 0 && !name.trim() ? "Give the sync a name" : null}
        onChange={(event) => update({ name: event.target.value, renamed: true })}
        onBlur={() => !name.trim() && update({ renamed: false })}
      />

      <Section title="Check for new photos every">
        <IntervalInput minutes={interval} onChange={(interval) => update({ interval })} />
      </Section>

      <div className="flex flex-col gap-5">
        <Switch
          label="Sync removals"
          description="If a photo is taken out of one album, it leaves the others too. It stays in every library and is never deleted."
          checked={mirror}
          onCheckedChange={(mirror) => update({ mirror })}
        />
        {mirror && (
          <Section title="Turn off again after">
            <EndInput until={until} onChange={(until) => update({ until })} />
          </Section>
        )}
      </div>

      <div className="flex flex-col gap-5">
        {members.length > 1 && <Outcome members={members} compare={!problem && !sameMembers} />}
        {error && <FieldError>{error}</FieldError>}
        <div className={cn("group/bee relative sm:self-start", bee && "mt-4")}>
          {bee && (
            <Bee
              mood={saving ? "flying" : "sitting"}
              className="absolute end-4 bottom-full -mb-0.5 [view-transition-name:bee]"
            />
          )}
          <Button type="submit" loading={saving} className="w-full sm:px-8">
            {isNew ? "Start sync" : "Save"}
          </Button>
        </div>
      </div>

      <AlbumPicker
        open={picking !== null}
        onOpenChange={(open) => {
          setPicking(open ? "" : null);
          if (!open) update({ link: undefined });
        }}
        initialQuery={picking ?? ""}
        chosen={members}
        onPick={pick}
        onAddServer={(link) => {
          saveDraft(pathname, { ...draft, link });
          navigate(`/servers/new?${new URLSearchParams({ next: pathname, ...(link && { link }) })}`);
        }}
      />

      <LeaveGuard
        when={() => dirty && !saved.current}
        allow={({ pathname, search }) => pathname === "/servers/new" && new URLSearchParams(search).has("next")}
        onLeave={() => dropDraft(pathname)}
      />
    </form>
  );
}

const Section = ({ title, children }: { title: string; children: ReactNode }) => (
  <section className="flex flex-col gap-3">
    <h2 className="font-medium">{title}</h2>
    {children}
  </section>
);

type RowProps = { member: Chosen; userName: string; onChange: (change: Partial<Chosen>) => void; onRemove: () => void };

function MemberRow({ member, userName, onChange, onRemove }: RowProps) {
  return (
    <div className="grid grid-cols-[3.5rem_1fr_auto] items-center gap-x-4 gap-y-3 rounded-2xl border bg-light-50 p-3 shadow-sm sm:grid-cols-[3.5rem_1fr_15rem_auto] dark:bg-light-100">
      <Cover serverId={member.server_id} assetId={member.cover_asset_id} className="rounded-xl" />
      <div className="min-w-0 leading-snug">
        <p className="line-clamp-2 font-medium wrap-anywhere">{member.album_name}</p>
        <p className="wrap-anywhere">
          {member.server_name}, {photos(member.asset_count)}
        </p>
      </div>
      <IconButton
        icon={mdiClose}
        label={`Remove ${member.album_name} on ${member.server_name}`}
        onClick={onRemove}
        className="self-start sm:order-last sm:self-center"
      />
      <div className="col-span-full sm:col-span-1">
        <ModeSelect
          value={member.mode}
          label={`Direction of ${member.album_name} on ${member.server_name}`}
          canReceive={member.can_edit}
          onValueChange={(mode) => onChange({ mode })}
        />
      </div>
      {!member.can_edit && (
        <p className="col-span-full">
          {userName} is only a Viewer of this album and cannot add photos to it. Change the role to Editor in Immich if
          the album should receive too.
        </p>
      )}
    </div>
  );
}

type Result = { key: string; preview?: Preview; error?: string };

function Outcome({ members, compare }: { members: Chosen[]; compare: boolean }) {
  const [result, setResult] = useState<Result>();
  const key = memberKey(members);

  useEffect(() => {
    if (!compare) return;
    const abort = new AbortController();
    const body = members.map(({ server_id, album_id, mode }) => ({ server_id, album_id, mode }));
    const timer = setTimeout(
      () =>
        api.preview(body, abort.signal).then(
          (preview) => setResult({ key, preview }),
          (error) => !abort.signal.aborted && setResult({ key, error: errorText(error) })
        ),
      300
    );
    return () => {
      clearTimeout(timer);
      abort.abort();
    };
  }, [key, compare]);

  const current = result?.key === key ? result : undefined;
  const incoming = current?.preview?.members.filter(({ will_receive }) => will_receive > 0);
  const place = (member: Omit<MemberIn, "mode">) => {
    const { album_id, server_name, album_name } = members.find((item) => keyOf(item) === keyOf(member))!;
    const twin = members.some((other) => other.album_id !== album_id && other.server_name === server_name);
    return twin ? `${album_name} on ${server_name}` : server_name;
  };

  return (
    <div className="flex flex-col gap-5 rounded-2xl bg-primary-50 p-4 sm:p-5 dark:bg-primary-100">
      <Flow
        members={members}
        caption={(member) => (
          <div className="leading-snug">
            <p className="line-clamp-2 font-medium wrap-anywhere">{member.server_name}</p>
            {members.some(({ album_name }) => album_name !== members[0].album_name) && (
              <p className="line-clamp-2 wrap-anywhere">{member.album_name}</p>
            )}
          </div>
        )}
      />
      {compare && (
        <div aria-live="polite" className="min-h-6 font-medium">
          {!current ? (
            <p className="flex gap-3">
              <Spinner className="text-primary" />
              Comparing the albums
            </p>
          ) : current.error ? (
            <FieldError>{current.error}</FieldError>
          ) : incoming?.length ? (
            <ul>
              {incoming.map((member) => (
                <li key={keyOf(member)} className="wrap-anywhere">
                  {photos(member.will_receive)} {member.will_receive === 1 ? "goes" : "go"} to {place(member)}
                </li>
              ))}
            </ul>
          ) : (
            <p>The albums already hold the same photos</p>
          )}
        </div>
      )}
    </div>
  );
}
