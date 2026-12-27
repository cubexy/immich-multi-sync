import { mdiPlus } from "@mdi/js";
import { Link } from "react-router";
import { useServers } from "~/api/servers";
import { loadSyncs, useSyncs } from "~/api/syncs";
import type { Sync } from "~/api/types";
import { Empty, LoadError } from "~/components/Empty";
import { Flow } from "~/components/Flow";
import { Page } from "~/components/Page";
import { Status } from "~/components/Status";
import { SyncActions } from "~/components/SyncActions";
import { moodOf } from "~/lib/syncState";
import { LinkButton } from "~/ui/Button";

export default function Syncs() {
  const { data: syncs, error } = useSyncs();
  return (
    <Page
      title="Syncs"
      actions={
        !!syncs?.length && (
          <LinkButton to="/syncs/new" leadingIcon={mdiPlus} className="px-4">
            New sync
          </LinkButton>
        )
      }
    >
      {syncs ? (
        syncs.length ? (
          <ul className="grid gap-4 sidebar:gap-6 min-[75rem]:grid-cols-2">
            {syncs.map((sync) => (
              <SyncCard key={sync.id} sync={sync} />
            ))}
          </ul>
        ) : (
          <FirstSteps />
        )
      ) : error ? (
        <LoadError message={error} retry={loadSyncs} />
      ) : (
        <ul className="grid gap-4 sidebar:gap-6 min-[75rem]:grid-cols-2" aria-busy="true" aria-label="Loading">
          {[0, 1, 2, 3].map((index) => (
            <li key={index} className="h-90 animate-pulse rounded-2xl bg-light-100" />
          ))}
        </ul>
      )}
    </Page>
  );
}

function SyncCard({ sync }: { sync: Sync }) {
  return (
    <li className="relative flex flex-col gap-5 rounded-2xl border bg-light-50 p-4 shadow-sm outline-offset-2 transition-colors hover:border-primary/50 has-[h2_a:focus-visible]:outline-2 has-[h2_a:focus-visible]:outline-primary sm:p-5 dark:bg-light-100">
      <div className="flex flex-col gap-2">
        <h2 className="text-lg/snug font-semibold wrap-anywhere lg:truncate">
          <Link to={`/syncs/${sync.id}`} prefetch="intent" className="outline-none after:absolute after:inset-0">
            {sync.name}
          </Link>
        </h2>
        <Status sync={sync} />
      </div>
      <Flow
        members={sync.members}
        mood={moodOf(sync)}
        caption={(member) => <p className="leading-snug font-medium wrap-anywhere lg:truncate">{member.server_name}</p>}
      />
      <div className="relative mt-auto flex w-fit gap-2">
        <SyncActions sync={sync} />
      </div>
    </li>
  );
}

function FirstSteps() {
  const { data: servers, error } = useServers();
  if (!servers) return error && <LoadError message={error} />;
  if (servers.length === 0)
    return (
      <Empty
        title="Keep albums on different Immich servers the same"
        action="Add your first server"
        to="/servers/new?next=/"
      >
        Add the servers your albums live on, then choose the albums that belong together.
      </Empty>
    );
  if (servers.length === 1)
    return (
      <Empty title={`${servers[0].name} is ready`} action="Add the second server" to="/servers/new?next=/">
        Now add the server that holds the other album. For two people on the same Immich server, add it again with the
        other account.
      </Empty>
    );
  return (
    <Empty title="Your servers are ready" action="Create the first sync" to="/syncs/new">
      Choose the albums that belong together and new photos travel between them on their own.
    </Empty>
  );
}
