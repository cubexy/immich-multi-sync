import asyncio
import logging
import shutil

import httpx
from sqlalchemy import or_, select

from immich_multi_sync import config
from immich_multi_sync.db import new_session, now
from immich_multi_sync.engine.history import end_leftover_runs, finish_run, start_run
from immich_multi_sync.engine.planner import AlbumState, plan
from immich_multi_sync.engine.runner import PARALLEL_PHOTOS, Runner, open_clients, read_album
from immich_multi_sync.events import EventBus
from immich_multi_sync.immich import ImmichError
from immich_multi_sync.models import Server, Sync
from immich_multi_sync.schemas import MemberIn, PreviewMember, PreviewOut, Progress

POLL_SECONDS = 5

log = logging.getLogger(__name__)


class SyncManager:
    def __init__(self, bus: EventBus, transport: httpx.AsyncBaseTransport | None = None):
        self._bus = bus
        self._transport = transport
        self._slots = asyncio.Semaphore(PARALLEL_PHOTOS)
        self._tasks: dict[int, asyncio.Task] = {}
        self._runners: dict[int, Runner] = {}
        self._scheduler: asyncio.Task | None = None
        self._stopping = False

    async def start(self) -> None:
        shutil.rmtree(config.DATA_DIR / "tmp", ignore_errors=True)
        end_leftover_runs()
        self._scheduler = asyncio.create_task(self._schedule())

    async def stop(self) -> None:
        self._stopping = True
        tasks = [*self._tasks.values(), *([self._scheduler] if self._scheduler else [])]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def run_now(self, sync_id: int) -> None:
        if sync_id in self._tasks or self._stopping:
            return
        self._runners[sync_id] = Runner(sync_id, self._bus, self._slots, self._transport)
        # Eager, so the run is in the database when this returns
        task = asyncio.Task(self._run(sync_id), loop=asyncio.get_running_loop(), eager_start=True)
        self._tasks[sync_id] = task
        task.add_done_callback(lambda _: self._ended(sync_id))

    async def cancel(self, sync_id: int) -> None:
        if task := self._tasks.get(sync_id):
            task.cancel()
            await asyncio.wait([task])

    def progress(self, sync_id: int) -> Progress | None:
        runner = self._runners.get(sync_id)
        return runner.progress if runner else None

    async def preview(self, members: list[MemberIn]) -> PreviewOut:
        with new_session() as db:
            servers = db.scalars(select(Server).where(Server.id.in_({member.server_id for member in members}))).all()
        async with open_clients(servers, self._transport) as clients:
            reads = (read_album(clients[m.server_id], m.album_id, m.mode != "send") for m in members)
            albums = [assets for _, assets in await asyncio.gather(*reads)]
        states = {}
        for key, (member, assets) in enumerate(zip(members, albums, strict=True)):
            # The content of external library photos is not known yet
            checksums = {
                asset.id: f"{key} {asset.id}" if asset.external else asset.checksum
                for asset in assets.values()
                if not asset.hidden
            }
            states[key] = AlbumState(member.mode, checksums)
        targets = [key for keys in plan(states, mirror_removals=False).copies.values() for key in keys]
        return PreviewOut(
            members=[
                PreviewMember(
                    server_id=member.server_id,
                    album_id=member.album_id,
                    asset_count=len(states[key].assets),
                    will_receive=targets.count(key),
                )
                for key, member in enumerate(members)
            ]
        )

    async def _schedule(self) -> None:
        while True:
            try:
                due = or_(Sync.next_run_at.is_(None), Sync.next_run_at <= now())
                with new_session() as db:
                    sync_ids = db.scalars(select(Sync.id).where(Sync.enabled, due)).all()
                for sync_id in sync_ids:
                    self.run_now(sync_id)
            except Exception:
                log.exception("Scheduling failed")
            await asyncio.sleep(POLL_SECONDS)

    async def _run(self, sync_id: int) -> None:
        with new_session() as db:
            sync = db.get(Sync, sync_id)
        if not sync:
            return
        runner = self._runners[sync_id]
        run_id = start_run(sync_id)
        self._bus.publish(sync_id)
        result = runner.result
        try:
            await runner.run(sync.mirrors_now)
            status = "partial" if result.failed or result.error else "success"
        except asyncio.CancelledError:
            status = "cancelled"
        except ImmichError as error:
            status, result.error = "failed", str(error)
        except Exception:
            log.exception("Sync %s stopped unexpectedly", sync.name)
            status, result.error = "failed", "Something unexpected went wrong, the log of this service has the details"
        finish_run(run_id, status, result, resume=self._stopping)
        log.info("Sync %s: %s, %s", sync.name, status, result)

    def _ended(self, sync_id: int) -> None:
        del self._tasks[sync_id]
        del self._runners[sync_id]
        self._bus.publish(sync_id)
