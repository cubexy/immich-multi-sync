import { useEffect, useState } from "react";
import { api } from "~/api/client";
import { loadAlbums } from "~/api/servers";
import { loadSyncs, putSync, useSyncs } from "~/api/syncs";
import type { Sync } from "~/api/types";
import { LoadError } from "~/components/Empty";
import { Page, useBack } from "~/components/Page";
import { SyncForm } from "~/components/SyncForm";
import { dayIn, isoDay } from "~/lib/time";
import { LinkButton } from "~/ui/Button";
import type { Route } from "./+types/sync-edit";

export default function EditSync({ params }: Route.ComponentProps) {
  const { data, error } = useSyncs();
  const sync = data?.find(({ id }) => id === Number(params.id));
  const parent = `/syncs/${params.id}`;
  return (
    <Page title={data && !sync ? "This sync does not exist" : "Edit sync"} back={parent} width="max-w-3xl">
      {sync ? (
        <Form sync={sync} parent={parent} />
      ) : data ? (
        <LinkButton to="/">Go to the syncs</LinkButton>
      ) : (
        error && <LoadError message={error} retry={loadSyncs} />
      )}
    </Page>
  );
}

function Form({ sync, parent }: { sync: Sync; parent: string }) {
  const goBack = useBack(parent);
  const [initial] = useState(() => ({
    name: sync.name,
    renamed: true,
    interval: sync.interval_minutes,
    mirror: sync.mirror_removals,
    until: sync.mirror_until ? isoDay(new Date(sync.mirror_until)) : sync.mirror_removals ? null : dayIn(7),
    members: sync.members.map(({ id: _, error: __, album_url: ___, ...member }) => ({ ...member, can_edit: true }))
  }));

  // roles may have changed
  useEffect(() => {
    new Set(sync.members.map(({ server_id }) => server_id)).forEach((id) => void loadAlbums(id));
  }, [sync.id]);

  return (
    <SyncForm
      initial={initial}
      submitText="Save"
      onSubmit={async (body) => {
        putSync(await api.editSync(sync.id, body));
        goBack();
      }}
    />
  );
}
