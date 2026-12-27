import { mdiPause, mdiPlay, mdiStop, mdiSync } from "@mdi/js";
import { useState } from "react";
import { pauseSync, resumeSync, runSync, stopSync } from "~/api/syncs";
import type { Sync } from "~/api/types";
import { Button } from "~/ui/Button";

const tonal = { variant: "tonal" } as const;
const ghost = { variant: "ghost", color: "secondary" } as const;

export function SyncActions({ sync }: { sync: Sync }) {
  const [stopping, setStopping] = useState(false);

  const stop = async () => {
    setStopping(true);
    await stopSync(sync.id);
    setStopping(false);
  };

  return (
    <>
      {sync.progress ? (
        <Button {...tonal} leadingIcon={mdiStop} loading={stopping} onClick={stop}>
          Stop
        </Button>
      ) : (
        <Button {...(sync.enabled ? tonal : ghost)} leadingIcon={mdiSync} onClick={() => runSync(sync.id)}>
          Sync now
        </Button>
      )}
      {sync.enabled ? (
        <Button {...ghost} leadingIcon={mdiPause} onClick={() => pauseSync(sync.id)}>
          Pause
        </Button>
      ) : (
        <Button {...tonal} leadingIcon={mdiPlay} onClick={() => resumeSync(sync.id)}>
          Resume
        </Button>
      )}
    </>
  );
}
