import { mdiAlertCircle, mdiImageMultipleOutline } from "@mdi/js";
import { useState } from "react";
import { api } from "~/api/client";
import { Icon } from "~/ui/Icon";
import { cn } from "~/ui/styles";

type Props = {
  serverId: number;
  assetId: string | null;
  broken?: boolean;
  large?: boolean;
  className?: string;
};

export function Cover({ serverId, assetId, broken, large, className }: Props) {
  const [failed, setFailed] = useState(false);
  return (
    <div className={cn("relative aspect-square w-full rounded-2xl bg-light-200", className)}>
      {assetId && !failed ? (
        <img
          src={api.thumbnail(serverId, assetId, large ? "preview" : "thumbnail")}
          alt=""
          loading="lazy"
          draggable={false}
          onError={() => setFailed(true)}
          className={cn("size-full rounded-[inherit] object-cover", broken && "opacity-60 grayscale")}
        />
      ) : (
        <div className="grid size-full place-items-center text-light-500">
          <Icon icon={mdiImageMultipleOutline} size="40%" />
        </div>
      )}
      {broken && (
        <span className="absolute -end-1.5 -top-1.5 rounded-full bg-light p-0.5 text-danger-600">
          <Icon icon={mdiAlertCircle} size="1.75rem" />
        </span>
      )}
    </div>
  );
}
