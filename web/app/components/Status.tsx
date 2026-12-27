import type { Sync } from "~/api/types";
import { syncState } from "~/lib/syncState";
import { useNow } from "~/lib/time";
import { Icon } from "~/ui/Icon";
import { ProgressBar } from "~/ui/ProgressBar";
import { cn, textColor } from "~/ui/styles";

export function Status({ sync, showFile }: { sync: Sync; showFile?: boolean }) {
  const state = syncState(sync, useNow());
  const { progress } = sync;
  return (
    <div className="flex w-full flex-col gap-2">
      <p className="flex gap-2">
        <Icon
          icon={state.icon}
          className={cn("mt-px", textColor[state.color], progress && "animate-spin [animation-duration:2.5s]")}
        />
        <span
          className={cn(
            "min-w-0 wrap-anywhere tabular-nums",
            !showFile && "lg:truncate",
            state.color === "danger" && textColor.danger
          )}
        >
          {state.text}
        </span>
      </p>
      {(progress || !showFile) && (
        <div className="h-2">
          {progress && (
            <ProgressBar
              label={state.text}
              value={progress.done}
              max={progress.phase === "comparing" ? 0 : progress.total}
            />
          )}
        </div>
      )}
      {progress && showFile && <p className="h-6 truncate">{progress.current}</p>}
    </div>
  );
}
