import { Page } from "~/components/Page";
import { LinkButton } from "~/ui/Button";

export default function NotFound() {
  return (
    <Page title="This page does not exist" back="/">
      <LinkButton to="/" className="w-fit">
        Go to the syncs
      </LinkButton>
    </Page>
  );
}
