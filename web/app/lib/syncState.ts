import { mdiAlertCircle, mdiCheckCircle, mdiClockOutline, mdiPauseCircle, mdiStopCircle, mdiSync } from "@mdi/js";
import type { Sync } from "~/api/types";
import type { Mood } from "~/components/Bee";
import type { Color } from "~/ui/styles";
import { formatNumber, photos } from "./text";
import { ago, until } from "./time";

export type SyncState = { kind: string; text: string; color: Color; icon: string };

const moods: Partial<Record<string, Mood>> = {
  paused: "sleeping",
  stopped: "sleeping",
  unreachable: "worried",
  failed: "worried",
  partial: "worried"
};

export const moodOf = (sync: Sync) => moods[syncState(sync, Date.now()).kind];

const phases = { comparing: "Comparing the albums", copying: "Copying", removing: "Removing" };

function progressText({ phase, done, total }: NonNullable<Sync["progress"]>) {
  if (phase === "comparing" || !total) return phases.comparing;
  return `${phases[phase]} ${formatNumber(done)} of ${photos(total)}`;
}

export const problemText = (failed: number) =>
  failed ? `${photos(failed)} could not be synced` : "Some photos could not be synced";

export function syncState(sync: Sync, now: number): SyncState {
  const { progress, last_run: run, last_checked_at: checked } = sync;
  if (progress) return { kind: progress.phase, text: progressText(progress), color: "primary", icon: mdiSync };
  if (!sync.enabled) return { kind: "paused", text: "Paused", color: "secondary", icon: mdiPauseCircle };

  // a later check without changes leaves no run
  const latest = !checked || (run?.finished_at && Date.parse(checked) - Date.parse(run.finished_at) < 5000);
  const broken = sync.members.find((member) => member.error);
  if (broken) return { kind: "unreachable", text: broken.error!, color: "danger", icon: mdiAlertCircle };
  if (latest && run?.status === "failed")
    return { kind: "failed", text: run.error ?? "The last sync failed", color: "danger", icon: mdiAlertCircle };
  if (latest && run?.status === "partial")
    return { kind: "partial", text: run.error ?? problemText(run.failed), color: "warning", icon: mdiAlertCircle };

  const next = sync.next_run_at && until(new Date(sync.next_run_at), now);
  if (latest && run?.status === "cancelled")
    return {
      kind: "stopped",
      text: next ? `Stopped, continues ${next}` : "Stopped",
      color: "secondary",
      icon: mdiStopCircle
    };
  if (!checked) return { kind: "waiting", text: "Starts in a moment", color: "secondary", icon: mdiClockOutline };
  return {
    kind: "ok",
    text: `Up to date, checked ${ago(new Date(checked), now)}`,
    color: "success",
    icon: mdiCheckCircle
  };
}
