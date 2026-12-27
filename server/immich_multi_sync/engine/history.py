from dataclasses import dataclass, field

from sqlalchemy import select

from immich_multi_sync.db import new_session, now
from immich_multi_sync.models import Issue, Run, Sync

KEEP_RUNS = 50
KEEP_ISSUES = 200


@dataclass
class Result:
    added: int = 0
    removed: int = 0
    failed: int = 0
    error: str | None = None
    issues: list[Issue] = field(default_factory=list)

    def __str__(self):
        return f"added {self.added}, removed {self.removed}, failed {self.failed}"

    def fail(self, server_name: str, filename: str, message: str) -> None:
        self.failed += 1
        if len(self.issues) < KEEP_ISSUES:
            self.issues.append(Issue(server_name=server_name, filename=filename, message=message))


def start_run(sync_id: int) -> int:
    with new_session.begin() as db:
        run = Run(sync_id=sync_id, status="running")
        db.add(run)
        db.flush()
        return run.id


def finish_run(run_id: int, status: str, result: Result, resume: bool = False) -> None:
    with new_session.begin() as db:
        run = db.get(Run, run_id)
        if not run:
            return
        sync = db.get_one(Sync, run.sync_id)
        run.status, run.finished_at, run.error = status, now(), result.error
        run.added, run.removed, run.failed = result.added, result.removed, result.failed
        run.issues = result.issues
        if status in ("success", "partial"):
            sync.last_checked_at = run.finished_at
        next_run = run.finished_at if resume else sync.next_run(run.finished_at)
        sync.next_run_at = next_run if sync.enabled else None

        others = db.scalars(select(Run).where(Run.sync_id == sync.id, Run.id != run_id).order_by(Run.id.desc())).all()
        if not (run.added or run.removed):
            if status == "success" or resume:
                db.delete(run)
            elif status != "cancelled" and others and _outcome(others[0]) == _outcome(run):
                others[0].finished_at = run.finished_at
                db.delete(run)
        for old in others[KEEP_RUNS - 1 :]:
            db.delete(old)


def end_leftover_runs() -> None:
    with new_session.begin() as db:
        for run in db.scalars(select(Run).where(Run.status == "running")):
            run.status, run.finished_at = "cancelled", now()
            sync = db.get_one(Sync, run.sync_id)
            sync.next_run_at = run.finished_at if sync.enabled else None


def _outcome(run: Run) -> tuple:
    issues = sorted((issue.server_name, issue.filename, issue.message) for issue in run.issues)
    return run.status, run.added, run.removed, run.failed, run.error, issues
