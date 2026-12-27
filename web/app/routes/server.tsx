import { mdiAlertCircle, mdiCheckCircle, mdiDeleteOutline } from "@mdi/js";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { api, errorText } from "~/api/client";
import { loadServers, useServers } from "~/api/servers";
import { useSyncs } from "~/api/syncs";
import type { Server, Sync } from "~/api/types";
import { LoadError } from "~/components/Empty";
import { Page, useBack } from "~/components/Page";
import { ServerForm } from "~/components/ServerForm";
import { Button, IconButton, LinkButton } from "~/ui/Button";
import { Icon } from "~/ui/Icon";
import { ConfirmModal, Modal } from "~/ui/Modal";
import { textColor } from "~/ui/styles";
import { toast } from "~/ui/Toast";
import type { Route } from "./+types/server";

export default function ServerPage({ params }: Route.ComponentProps) {
  const { data, error } = useServers();
  const syncs = useSyncs().data;
  const server = data?.find(({ id }) => id === Number(params.id));
  const goBack = useBack("/servers");
  const [removing, setRemoving] = useState(false);

  if (!server)
    return (
      <Page title={data ? "This server does not exist" : "Server"} back="/servers">
        {data ? (
          <LinkButton to="/servers">Go to the servers</LinkButton>
        ) : (
          error && <LoadError message={error} retry={loadServers} />
        )}
      </Page>
    );

  const used = (syncs ?? []).filter(({ members }) => members.some(({ server_id }) => server_id === server.id));

  return (
    <Page
      title={server.name}
      back="/servers"
      width="max-w-3xl"
      actions={
        <>
          <Button
            variant="ghost"
            color="secondary"
            leadingIcon={mdiDeleteOutline}
            className="hidden sm:flex"
            onClick={() => setRemoving(true)}
          >
            Remove
          </Button>
          <IconButton icon={mdiDeleteOutline} label="Remove" className="sm:hidden" onClick={() => setRemoving(true)} />
        </>
      }
    >
      <div className="flex flex-col gap-8">
        <p className="flex gap-2">
          <Icon
            icon={server.error ? mdiAlertCircle : mdiCheckCircle}
            className={server.error ? textColor.danger : textColor.success}
          />
          <span className="min-w-0 wrap-anywhere">
            {server.error ?? (
              <>
                Connected as <strong>{server.user_name}</strong> ({server.user_email}), Immich {server.version}
              </>
            )}
          </span>
        </p>
        <ServerForm
          key={server.id}
          server={server}
          submitText="Save"
          onSubmit={async ({ name, url, api_key }) => {
            await api.editServer(server.id, { name, url, api_key: api_key || undefined });
            await loadServers();
            toast.success("Saved");
            goBack();
          }}
        />
      </div>
      {used.length ? (
        <InUseModal server={server} syncs={used} open={removing} onOpenChange={setRemoving} />
      ) : (
        <RemoveModal server={server} open={removing} onOpenChange={setRemoving} />
      )}
    </Page>
  );
}

type ModalProps = { server: Server; open: boolean; onOpenChange: (open: boolean) => void };

function InUseModal({ server, syncs, ...props }: ModalProps & { syncs: Sync[] }) {
  return (
    <Modal {...props} title={`${server.name} is still in use`}>
      <p>Delete these syncs or take the server out of them first:</p>
      <ul className="mt-2">
        {syncs.map((sync) => (
          <li key={sync.id}>
            <Link
              to={`/syncs/${sync.id}`}
              className="flex min-h-11 items-center rounded-lg font-medium wrap-anywhere text-primary outline-primary hover:underline focus-visible:outline-2"
            >
              {sync.name}
            </Link>
          </li>
        ))}
      </ul>
    </Modal>
  );
}

function RemoveModal({ server, ...props }: ModalProps) {
  const navigate = useNavigate();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const remove = async () => {
    setLoading(true);
    setError(null);
    try {
      await api.removeServer(server.id);
      navigate("/servers", { replace: true });
      toast.success(`${server.name} was removed`);
    } catch (error) {
      setError(errorText(error));
      setLoading(false);
    }
  };

  return (
    <ConfirmModal
      {...props}
      title={`Remove ${server.name}?`}
      confirmText="Remove"
      loading={loading}
      error={error}
      onConfirm={remove}
    >
      <p>Only the connection is removed, nothing changes on the server itself.</p>
    </ConfirmModal>
  );
}
