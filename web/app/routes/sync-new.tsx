import { useState } from "react";
import { useNavigate } from "react-router";
import { api } from "~/api/client";
import { putSync } from "~/api/syncs";
import { Page } from "~/components/Page";
import { SyncForm } from "~/components/SyncForm";
import { getBee } from "~/lib/beeSetting";
import type { Draft } from "~/lib/draft";
import { dayIn } from "~/lib/time";

export default function NewSync() {
  const navigate = useNavigate();
  const [initial] = useState<Draft>(() => ({
    name: "",
    renamed: false,
    interval: 15,
    mirror: false,
    until: dayIn(7),
    members: []
  }));
  return (
    <Page title="New sync" back="/" width="max-w-3xl">
      <SyncForm
        initial={initial}
        isNew
        onSubmit={async (body) => {
          const sync = await api.addSync(body);
          putSync(sync);
          navigate(`/syncs/${sync.id}`, { replace: true, viewTransition: getBee() });
        }}
      />
    </Page>
  );
}
