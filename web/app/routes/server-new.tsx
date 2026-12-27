import { useNavigate, useSearchParams } from "react-router";
import { api } from "~/api/client";
import { loadServers } from "~/api/servers";
import { Page, useBack } from "~/components/Page";
import { ServerForm } from "~/components/ServerForm";
import { parseAlbumLink } from "~/lib/albumLink";
import { safeNext } from "~/lib/next";
import { toast } from "~/ui/Toast";

export default function NewServer() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const next = safeNext(params, "/servers");
  const goBack = useBack(next);
  return (
    <Page title="Add server" back={next} width="max-w-3xl">
      <ServerForm
        initialUrl={parseAlbumLink(params.get("link") ?? "")?.origin}
        submitText="Add server"
        onSubmit={async (values) => {
          const server = await api.addServer(values);
          await loadServers();
          toast.success(`${server.name} was added`);
          if (params.has("next")) goBack();
          else navigate("/servers", { replace: true });
        }}
      />
    </Page>
  );
}
