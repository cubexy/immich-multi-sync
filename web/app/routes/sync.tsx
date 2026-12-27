import { mdiDeleteOutline, mdiPencilOutline } from "@mdi/js";
import { useState } from "react";
import { useNavigate } from "react-router";
import { api, errorText } from "~/api/client";
import { dropSync, loadSyncs, useSyncs } from "~/api/syncs";
import type { Sync } from "~/api/types";
import { LoadError } from "~/components/Empty";
import { Flow } from "~/components/Flow";
import { History } from "~/components/History";
import { Page } from "~/components/Page";
import { Status } from "~/components/Status";
import { SyncActions } from "~/components/SyncActions";
import { useBee } from "~/lib/beeSetting";
import { moodOf } from "~/lib/syncState";
import { photos } from "~/lib/text";
import { dayText, interval, until, useNow } from "~/lib/time";
import { Button, LinkButton } from "~/ui/Button";
import { FieldError } from "~/ui/Field";
import { Menu } from "~/ui/Menu";
import { ConfirmModal } from "~/ui/Modal";
import { toast } from "~/ui/Toast";
import type { Route } from "./+types/sync";

export default function SyncPage({ params }: Route.ComponentProps) {
  const { data, error } = useSyncs();
  const sync = data?.find(({ id }) => id === Number(params.id));
  const navigate = useNavigate();
  const [deleting, setDeleting] = useState(false);
  const bee = useBee();

  if (!sync)
    return (
      <Page title={data ? "This sync does not exist" : "Sync"} back="/">
        {data ? (
          <LinkButton to="/">Go to the syncs</LinkButton>
        ) : (
          error && <LoadError message={error} retry={loadSyncs} />
        )}
      </Page>
    );

  return (
    <Page
      title={sync.name}
      back="/"
      width="max-w-3xl"
      actions={
        <>
          <div className="hidden gap-1 sm:flex">
            <LinkButton to="edit" variant="ghost" color="secondary" leadingIcon={mdiPencilOutline}>
              Edit
            </LinkButton>
            <Button variant="ghost" color="secondary" leadingIcon={mdiDeleteOutline} onClick={() => setDeleting(true)}>
              Delete
            </Button>
          </div>
          <Menu
            className="sm:hidden"
            items={[
              { title: "Edit", icon: mdiPencilOutline, onSelect: () => navigate("edit") },
              { title: "Delete", icon: mdiDeleteOutline, color: "danger", onSelect: () => setDeleting(true) }
            ]}
          />
        </>
      }
    >
      <div className="flex flex-col gap-10">
        <section aria-label="Albums" className={bee ? "flex flex-col gap-10" : "flex flex-col gap-7"}>
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:gap-8">
            <div className="flex min-w-0 grow flex-col gap-1">
              <Status sync={sync} showFile />
              <Schedule sync={sync} />
            </div>
            <div className="flex shrink-0 gap-2 sm:-me-4">
              <SyncActions sync={sync} />
            </div>
          </div>
          <Flow
            members={sync.members}
            openable
            mood={moodOf(sync)}
            caption={(member) => (
              <div className="leading-snug">
                <p className="font-medium wrap-anywhere">{member.server_name}</p>
                <p className="line-clamp-3 wrap-anywhere group-hover:underline">{member.album_name}</p>
                <p>{photos(member.asset_count)}</p>
              </div>
            )}
          />
          <MemberErrors sync={sync} />
        </section>
        <History sync={sync} />
      </div>
      <DeleteModal sync={sync} open={deleting} onOpenChange={setDeleting} />
    </Page>
  );
}

function Schedule({ sync }: { sync: Sync }) {
  const now = useNow();
  if (sync.progress || !sync.enabled || !sync.next_run_at) return null;
  const end = sync.mirror_until && new Date(sync.mirror_until);
  return (
    <>
      <p>
        Checks every {interval(sync.interval_minutes)}, next {until(new Date(sync.next_run_at), now)}
      </p>
      {end && end.getTime() > now && <p>Removals are synced until {dayText(end, now)}</p>}
    </>
  );
}

function MemberErrors({ sync }: { sync: Sync }) {
  const broken = sync.members.filter((member) => member.error);
  if (broken.length < 2) return null;
  return broken.map((member) => (
    <FieldError key={member.id}>
      {member.server_name}: {member.error}
    </FieldError>
  ));
}

function DeleteModal({ sync, ...props }: { sync: Sync; open: boolean; onOpenChange: (open: boolean) => void }) {
  const navigate = useNavigate();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const remove = async () => {
    setLoading(true);
    setError(null);
    try {
      await api.removeSync(sync.id);
      navigate("/", { replace: true });
      dropSync(sync.id);
      toast.success(`${sync.name} was deleted`);
    } catch (error) {
      setError(errorText(error));
      setLoading(false);
    }
  };

  return (
    <ConfirmModal
      {...props}
      title="Delete this sync?"
      confirmText="Delete"
      loading={loading}
      error={error}
      onConfirm={remove}
    >
      <p>The albums are no longer kept the same. All photos stay where they are, on every server.</p>
    </ConfirmModal>
  );
}
