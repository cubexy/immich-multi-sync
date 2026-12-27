import { mdiAlertCircle, mdiCheckCircle, mdiChevronDown, mdiStopCircle } from "@mdi/js";
import { Collapsible } from "radix-ui";
import { useEffect, useState } from "react";
import { api, errorText } from "~/api/client";
import type { Issue, Run, Sync } from "~/api/types";
import { problemText } from "~/lib/syncState";
import { photos } from "~/lib/text";
import { ago, fullTime, useNow } from "~/lib/time";
import { Icon } from "~/ui/Icon";
import { FieldError } from "~/ui/Field";
import { Spinner } from "~/ui/Spinner";
import { cn, textColor } from "~/ui/styles";

const looks = {
  running: { icon: mdiCheckCircle, color: textColor.primary },
  success: { icon: mdiCheckCircle, color: textColor.success },
  partial: { icon: mdiAlertCircle, color: textColor.warning },
  failed: { icon: mdiAlertCircle, color: textColor.danger },
  cancelled: { icon: mdiStopCircle, color: textColor.secondary }
};

function summary({ status, added, removed, failed, error }: Run) {
  if (status === "failed") return error ?? "The sync failed";
  const parts = [
    added && `${photos(added)} copied`,
    removed && `${photos(removed)} removed`,
    failed && problemText(failed)
  ].filter(Boolean);
  if (status === "cancelled") parts.unshift("Stopped");
  if (error) parts.push(error);
  return parts.join(", ") || "Nothing to do";
}

export function History({ sync }: { sync: Sync }) {
  const [runs, setRuns] = useState<Run[]>();
  const [error, setError] = useState<string>();
  const { id, last_run } = sync;
  const running = !!sync.progress;

  useEffect(() => {
    if (running) return;
    let current = true;
    api.runs(id).then(
      (data) => current && (setRuns(data), setError(undefined)),
      (error) => current && setError(errorText(error))
    );
    return () => void (current = false);
  }, [id, running, last_run?.id, last_run?.finished_at]);

  const finished = runs?.filter((run) => run.status !== "running");
  if (error) return <FieldError>{error}</FieldError>;
  if (!finished?.length) return null;
  return (
    <section>
      <h2 className="mb-2 text-lg font-semibold">History</h2>
      <ul className="divide-y">
        {finished.map((run) => (
          <Entry key={run.id} syncId={id} run={run} inset={finished.some(({ failed }) => failed)} />
        ))}
      </ul>
    </section>
  );
}

function Entry({ syncId, run, inset }: { syncId: number; run: Run; inset: boolean }) {
  const { icon, color } = looks[run.status];
  const time = new Date(run.finished_at ?? run.started_at);
  const now = useNow();
  const content = (
    <>
      <Icon icon={icon} className={cn("mt-px", color)} />
      <span className="flex min-w-0 grow flex-col text-start sm:flex-row sm:justify-between sm:gap-6">
        <span className="min-w-0 wrap-anywhere">{summary(run)}</span>
        <time dateTime={time.toISOString()} title={fullTime.format(time)} className="shrink-0">
          {ago(time, now)}
        </time>
      </span>
    </>
  );
  const row = "flex w-full gap-3 py-3";
  if (!run.failed) return <li className={cn(row, inset && "sm:pe-9")}>{content}</li>;
  return (
    <Collapsible.Root asChild>
      <li>
        <Collapsible.Trigger
          className={cn(
            row,
            "group rounded-lg outline-offset-2 outline-primary hover:text-primary focus-visible:outline-2"
          )}
        >
          {content}
          <Icon
            icon={mdiChevronDown}
            size="1.5rem"
            className="transition-transform group-data-[state=open]:rotate-180"
          />
        </Collapsible.Trigger>
        <Collapsible.Content>
          <Issues syncId={syncId} runId={run.id} />
        </Collapsible.Content>
      </li>
    </Collapsible.Root>
  );
}

function Issues({ syncId, runId }: { syncId: number; runId: number }) {
  const [issues, setIssues] = useState<{ list: Issue[]; more: number }>();
  const [error, setError] = useState<string>();

  useEffect(() => {
    api.run(syncId, runId).then(
      (run) => setIssues({ list: run.issues, more: run.failed - run.issues.length }),
      (error) => setError(errorText(error))
    );
  }, [syncId, runId]);

  if (error) return <FieldError>{error}</FieldError>;
  if (!issues) return <Spinner className="ms-9 mb-4" />;
  return (
    <ul className="flex flex-col gap-3 ps-9 pb-4">
      {issues.list.map((issue, index) => (
        <li key={index} className="wrap-anywhere">
          <p className="font-medium">{[issue.filename, issue.server_name].filter(Boolean).join(" on ")}</p>
          <p>{issue.message}</p>
        </li>
      ))}
      {issues.more > 0 && <li>and {photos(issues.more)} more</li>}
    </ul>
  );
}
