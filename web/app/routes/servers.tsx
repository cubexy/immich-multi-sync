import { mdiPlus, mdiServer } from "@mdi/js";
import { Link } from "react-router";
import { loadServers, useServers } from "~/api/servers";
import { Empty, LoadError } from "~/components/Empty";
import { Page } from "~/components/Page";
import { hostName } from "~/lib/text";
import { LinkButton } from "~/ui/Button";
import { Icon } from "~/ui/Icon";
import { Warning } from "~/ui/Warning";

export default function Servers() {
  const { data: servers, error } = useServers();
  return (
    <Page
      title="Servers"
      back="/"
      actions={
        !!servers?.length && (
          <LinkButton to="new" leadingIcon={mdiPlus} className="px-4">
            Add server
          </LinkButton>
        )
      }
    >
      {servers ? (
        servers.length ? (
          <ul className="grid gap-4 sidebar:gap-6 lg:grid-cols-2">
            {servers.map((server) => (
              <li
                key={server.id}
                className="relative flex items-center gap-4 rounded-2xl border bg-light-50 p-4 shadow-sm outline-offset-2 transition-colors hover:border-primary/50 has-[h2_a:focus-visible]:outline-2 has-[h2_a:focus-visible]:outline-primary sm:p-5 dark:bg-light-100"
              >
                <span className="grid size-12 shrink-0 place-items-center rounded-xl bg-primary/10 text-primary">
                  <Icon icon={mdiServer} size="1.75rem" />
                </span>
                <div className="flex min-w-0 flex-1 flex-col gap-1">
                  <h2 className="text-lg/snug font-semibold wrap-anywhere">
                    <Link
                      to={`/servers/${server.id}`}
                      prefetch="intent"
                      className="outline-none after:absolute after:inset-0"
                    >
                      {server.name}
                    </Link>
                  </h2>
                  <p className="wrap-anywhere">
                    {server.user_name} on {hostName(server.url)}
                  </p>
                </div>
                {server.error && <Warning message={server.error} />}
              </li>
            ))}
          </ul>
        ) : (
          <Empty title="No servers yet" action="Add your first server" to="new">
            Add the Immich servers your albums live on.
          </Empty>
        )
      ) : error ? (
        <LoadError message={error} retry={loadServers} />
      ) : (
        <ul className="grid gap-4 sidebar:gap-6 lg:grid-cols-2" aria-busy="true" aria-label="Loading">
          {[0, 1].map((index) => (
            <li key={index} className="h-24 animate-pulse rounded-2xl bg-light-100" />
          ))}
        </ul>
      )}
    </Page>
  );
}
