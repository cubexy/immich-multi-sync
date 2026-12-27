import { mdiGithub } from "@mdi/js";
import { ExternalLink } from "~/ui/Button";
import { Icon } from "~/ui/Icon";
import { cn } from "~/ui/styles";

export const Version = ({ className }: { className?: string }) => (
  <ExternalLink
    href="https://github.com/cubexy/immich-multi-sync"
    aria-label={`Version ${APP_VERSION} on GitHub`}
    className={cn("flex w-fit items-center gap-2 text-sm text-dark/70 hover:underline", className)}
  >
    <Icon icon={mdiGithub} />
    {APP_VERSION}
  </ExternalLink>
);
