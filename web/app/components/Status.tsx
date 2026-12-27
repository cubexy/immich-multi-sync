import type { Sync } from "~/api/types";
import { useBee } from "~/lib/beeSetting";
import { syncState } from "~/lib/syncState";
import { useNow } from "~/lib/time";
import { Icon } from "~/ui/Icon";
import { ProgressBar } from "~/ui/ProgressBar";
import { cn, textColor } from "~/ui/styles";
import { Bee } from "./Bee";

export function Status({ sync, showFile }: { sync: Sync; showFile?: boolean }) {
  const state = syncState(sync, useNow());
  const { progress } = sync;
  const bee = useBee();
  const flying = bee && (progress || state.kind === "waiting");
  const percent = progress?.total && progress.phase !== "comparing" ? (100 * progress.done) / progress.total : 0;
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
      {(progress || flying || !showFile) && (
        <div className={cn("relative h-2", bee && "mt-1.5")}>
          {progress && (
            <ProgressBar
              label={state.text}
              value={progress.done}
              max={progress.phase === "comparing" ? 0 : progress.total}
            />
          )}
          {flying && (
            <Bee
              mood="flying"
              className={cn(
                "absolute -top-3.5 w-8 transition-[left,translate] duration-700 ease-in-out",
                showFile && "[view-transition-name:bee]"
              )}
              style={{ left: `${percent}%`, translate: `-${percent}%` }}
            />
          )}
        </div>
      )}
      {progress && showFile && <p className="h-6 truncate">{progress.current}</p>}
    </div>
  );
}
