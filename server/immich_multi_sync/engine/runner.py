import asyncio
import shutil
from collections.abc import AsyncIterator, Coroutine, Iterable
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from typing import Any
from uuid import uuid4

import httpx
from cryptography.fernet import InvalidToken
from sqlalchemy import select, update
from sqlalchemy.orm import joinedload

from immich_multi_sync import config
from immich_multi_sync.crypto import decrypt
from immich_multi_sync.db import new_session
from immich_multi_sync.engine import memory
from immich_multi_sync.engine.history import Result
from immich_multi_sync.engine.planner import AlbumState, Seen, plan
from immich_multi_sync.events import EventBus
from immich_multi_sync.immich import Album, Asset, Immich, ImmichError
from immich_multi_sync.models import Member, Server
from immich_multi_sync.schemas import Progress

PARALLEL_PHOTOS = 3
PARALLEL_LOOKUPS = 8
BATCH_SIZE = 25
STOP_SECONDS = 5
EXTRA_LISTINGS = 4
PUBLISH_SECONDS = 0.5
MAX_KEPT_BYTES = 20 * 1024**3


@asynccontextmanager
async def open_clients(servers: Iterable[Server], transport: httpx.AsyncBaseTransport | None):
    clients = {}
    try:
        for server in servers:
            try:
                key = decrypt(server.api_key)
            except InvalidToken:
                raise ImmichError(
                    f"The saved API key for {server.name} cannot be read, please enter it again"
                ) from None
            clients[server.id] = Immich(server.url, key, transport, server.name)
        yield clients
    finally:
        for client in clients.values():
            await client.close()


async def read_album(client: Immich, album_id: str, receives: bool) -> tuple[Album, dict[str, Asset]]:
    album = await client.album(album_id)
    if receives and not album.can_edit:
        raise ImmichError(f"The album is only shared as Viewer on {client.name}, please change that to Editor")
    assets = await client.assets(album_id)
    # Pages can skip photos while the album changes or when dates are equal
    for _ in range(EXTRA_LISTINGS):
        if sum(not asset.hidden for asset in assets.values()) >= album.asset_count:
            break
        album = await client.album(album_id)
        assets |= await client.assets(album_id)
    return album, assets


async def finish(work: Coroutine[Any, Any, None]) -> None:
    """Lets short work end properly when the run is cancelled meanwhile."""
    task = asyncio.create_task(work)
    try:
        await asyncio.shield(task)
    except asyncio.CancelledError:
        await asyncio.wait([task], timeout=STOP_SECONDS)
        task.cancel()
        raise


@dataclass
class Side:
    member: Member
    client: Immich
    memory: dict[str, Seen]
    assets: dict[str, Asset] | None = None
    count: int = 0
    cover: str | None = None
    source_ids: dict[str, str] = field(default_factory=dict)
    waiting: list[tuple[str, str, str]] = field(default_factory=list)
    can_read: bool = True
    can_write: bool = True

    @property
    def sends(self) -> bool:
        return self.member.mode != "receive"

    @property
    def receives(self) -> bool:
        return self.member.mode != "send"


@dataclass
class Photo:
    asset: Asset
    path: Path
    video: Asset | None = None
    video_path: Path | None = None


class Runner:
    def __init__(
        self,
        sync_id: int,
        bus: EventBus,
        slots: asyncio.Semaphore,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.sync_id = sync_id
        self.result = Result()
        self.progress = Progress(phase="comparing")
        self._bus = bus
        self._slots = slots
        self._transport = transport
        self._published = 0.0
        self._sides: dict[int, Side] = {}
        self._kept: dict[str, Path] = {}
        self._open_targets: dict[str, int] = {}

    async def run(self, mirror_removals: bool) -> None:
        with new_session() as db:
            query = select(Member).where(Member.sync_id == self.sync_id).options(joinedload(Member.server))
            members = db.scalars(query.order_by(Member.id)).all()
        servers = {member.server_id: member.server for member in members}
        async with open_clients(servers.values(), self._transport) as clients:
            errors = await asyncio.gather(*(self._check(server, clients[id]) for id, server in servers.items()))
            broken = dict(zip(servers, errors, strict=True))
            self._sides = {
                member.id: Side(member, clients[member.server_id], await self._in_thread(memory.load, member.id))
                for member in members
            }
            await asyncio.gather(*(self._read(side, broken[side.member.server_id]) for side in self._sides.values()))
            self._require_partners()
            folder = config.DATA_DIR / "tmp"
            folder.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=folder) as run_folder:
                try:
                    await self._sync(Path(run_folder), mirror_removals)
                finally:
                    for side in self._sides.values():
                        if side.assets is not None:
                            self._save_member(side, asset_count=side.count, cover_asset_id=side.cover)

    async def _sync(self, folder: Path, mirror_removals: bool) -> None:
        await self._hash_externals(folder)
        copies, removals = await self._plan(mirror_removals)
        await self._remove(removals)
        await self._copy(copies, folder)

    async def _check(self, server: Server, client: Immich) -> ImmichError | None:
        error = None
        values: dict[str, str | None] = {"error": None}
        try:
            found = await client.check(patient=True)
            values |= {"version": found.version, "user_name": found.user_name, "user_email": found.user_email}
            if found.missing_permissions:
                missing = ", ".join(found.missing_permissions)
                raise ImmichError(f"The API key for {server.name} lacks these permissions: {missing}")
        except ImmichError as problem:
            error = problem
            values = {"error": str(problem)}
        with new_session.begin() as db:
            db.execute(update(Server).where(Server.id == server.id).values(values))
        return error

    async def _read(self, side: Side, error: ImmichError | None) -> None:
        member = side.member
        try:
            if error:
                raise error
            album, assets = await read_album(side.client, member.album_id, side.receives)
            known = {asset_id for asset_id, seen in side.memory.items() if seen.in_album}
            assets = {id: asset for id, asset in assets.items() if not asset.hidden or id in known}
            for asset in await self._look_again(side, known - assets.keys()):
                assets[asset.id] = asset
        except ImmichError as problem:
            self.result.error = self.result.error or str(problem)
            self._save_member(side, error=str(problem))
            return
        for asset in assets.values():
            if asset.external and asset.id in side.memory:
                asset.checksum = side.memory[asset.id].checksum
        side.assets = assets
        side.count = len(assets)
        side.cover = album.cover_asset_id
        values = {"album_name": album.name, "cover_asset_id": side.cover, "asset_count": side.count}
        self._save_member(side, error=None, **values)

    async def _look_again(self, side: Side, missing: Iterable[str]) -> list[Asset]:
        """Pages can skip a photo while the album changes, so each missing one is looked up."""
        lookups = asyncio.Semaphore(PARALLEL_LOOKUPS)

        async def look(asset_id: str) -> Asset | None:
            async with lookups:
                asset = await side.client.find_in_album(side.member.album_id, asset_id)
                if asset:
                    # An unplugged external library puts its photos in the trash
                    return asset if asset.offline or not asset.trashed else None
                asset = await side.client.asset(asset_id)
                # Became the video part of a live photo
                return asset if asset and asset.hidden and not asset.trashed else None

        try:
            async with asyncio.TaskGroup() as group:
                tasks = [group.create_task(look(asset_id)) for asset_id in missing]
        except ExceptionGroup as errors:
            raise errors.exceptions[0] from None
        return [asset for task in tasks if (asset := task.result())]

    def _require_partners(self) -> None:
        readable = [side for side in self._sides.values() if side.assets is not None]
        if len(readable) < 2:
            raise ImmichError(self.result.error or "A sync needs at least two albums")
        if not any(side.sends for side in readable) or not any(side.receives for side in readable):
            raise ImmichError(self.result.error or "A sync needs an album that sends and one that receives")

    async def _hash_externals(self, folder: Path) -> None:
        """Immich only knows a checksum of the path for these."""
        unknown = [
            (side, asset)
            for side in self._sides.values()
            for asset in list((side.assets or {}).values())
            if asset.external and asset.id not in side.memory
        ]
        room = min(shutil.disk_usage(folder).free // 2, MAX_KEPT_BYTES)

        async def read(item: tuple[Side, Asset]) -> None:
            nonlocal room
            side, asset = item
            del side.assets[asset.id]
            if not side.can_read:
                return
            self._report(current=asset.filename, done=self.progress.done + 1)
            path = folder / uuid4().hex
            try:
                asset.checksum = await side.client.download(asset.id, path, self._count_bytes)
            except ImmichError as error:
                self._problem(side, asset.filename, error, "can_read")
                return
            side.memory[asset.id] = Seen(asset.checksum, in_album=False)
            memory.save(side.member.id, {asset.id: side.memory[asset.id]})
            side.assets[asset.id] = asset
            size = path.stat().st_size
            if side.sends and size <= room and asset.checksum not in self._kept:
                self._kept[asset.checksum] = path
                room -= size
            else:
                path.unlink()

        if unknown:
            self._report(total=len(unknown))
            await self._each_photo(unknown, read)

    async def _plan(self, mirror_removals: bool) -> tuple[dict[str, list[int]], dict[int, list[str]]]:
        def work():
            albums = {}
            for id, side in self._sides.items():
                checksums = None if side.assets is None else {a.id: a.checksum for a in side.assets.values()}
                albums[id] = AlbumState(side.member.mode, checksums, side.memory)
            result = plan(albums, mirror_removals)
            memory.replace({id: (side.memory, result.memory[id]) for id, side in self._sides.items()})
            for id, side in self._sides.items():
                if side.sends and side.assets is not None:
                    leaving = set(result.removals.get(id, ()))
                    side.source_ids = {a.checksum: a.id for a in side.assets.values() if a.id not in leaving}
            return result.copies, result.removals

        return await self._in_thread(work)

    async def _remove(self, removals: dict[int, list[str]]) -> None:
        if not removals:
            return
        self._report(phase="removing", done=0, total=sum(map(len, removals.values())), current=None)
        for member_id, asset_ids in removals.items():
            side = self._sides[member_id]
            for start in range(0, len(asset_ids), BATCH_SIZE):
                batch = asset_ids[start : start + BATCH_SIZE]
                if side.can_write:
                    await finish(self._remove_batch(side, batch))
                self._report(done=self.progress.done + len(batch))

    async def _remove_batch(self, side: Side, asset_ids: list[str]) -> None:
        try:
            results = await side.client.remove(side.member.album_id, asset_ids)
        except ImmichError as error:
            for asset_id in asset_ids:
                self._problem(side, side.assets[asset_id].filename, error, "can_write")
            return
        gone = {}
        for asset_id in asset_ids:
            reason = results.get(asset_id, "unknown")
            if reason in (None, "not_found"):
                gone[asset_id] = Seen(side.assets[asset_id].checksum, in_album=False)
                self.result.removed += reason is None
            else:
                error = ImmichError(f"{side.client.name} did not let the photo leave the album ({reason})")
                self._problem(side, side.assets[asset_id].filename, error)
        memory.save(side.member.id, gone)
        side.count -= len(gone)

    async def _copy(self, copies: dict[str, list[int]], folder: Path) -> None:
        if not copies:
            return
        self._report(phase="copying", done=0, total=len(copies), current=None)
        self._open_targets = {checksum: len(targets) for checksum, targets in copies.items()}
        try:
            uploads: dict[str, list[Side]] = {}
            for side in self._sides.values():
                wanted = [checksum for checksum, targets in copies.items() if side.member.id in targets]
                for checksum in await self._add_owned(side, wanted):
                    uploads.setdefault(checksum, []).append(side)
            await self._each_photo(uploads.items(), lambda item: self._transfer(*item, folder))
        except asyncio.CancelledError:
            with suppress(TimeoutError):
                async with asyncio.timeout(STOP_SECONDS):
                    await self._add_waiting()
            raise
        await self._add_waiting()

    async def _add_owned(self, side: Side, checksums: list[str]) -> list[str]:
        """Adds what the library already has and returns the rest."""
        try:
            owned = await side.client.owned(checksums)
        except ImmichError as error:
            self._problem(side, self._filename(checksums[0]), error, "can_write")
            for checksum in checksums:
                self._target_done(checksum)
            return []
        for checksum, found in owned.items():
            if found.trashed:
                self._problem(side, self._filename(checksum), self._in_trash(side))
            elif side.can_write:
                await self._add(side, checksum, found.asset_id, self._filename(checksum))
            self._target_done(checksum)
        return [checksum for checksum in checksums if checksum not in owned]

    async def _transfer(self, checksum: str, targets: list[Side], folder: Path) -> None:
        if any(side.can_write for side in targets):
            async with self._photo(checksum, folder) as photo:
                if photo:
                    await asyncio.gather(*(self._upload(side, checksum, photo) for side in targets if side.can_write))
        for _ in targets:
            self._target_done(checksum)

    @asynccontextmanager
    async def _photo(self, checksum: str, folder: Path) -> AsyncIterator[Photo | None]:
        photo = None
        problem = None
        for side in self._sources(checksum):
            asset = side.assets[side.source_ids[checksum]]
            self._report(current=asset.filename)
            path = self._kept.pop(checksum, None) or folder / uuid4().hex
            photo = Photo(asset, path, video_path=folder / uuid4().hex)
            try:
                await self._download(side, photo, checksum)
                break
            except ImmichError as error:
                self._discard(photo)
                photo = None
                if await self._still_listed(side, asset, error):
                    problem = side, asset.filename, error, "can_read"
        if problem and not photo:
            self._problem(*problem)
        try:
            yield photo
        finally:
            if photo:
                self._discard(photo)

    async def _download(self, side: Side, photo: Photo, checksum: str) -> None:
        asset, client = photo.asset, side.client
        if asset.live_video_id:
            video = await client.asset(asset.live_video_id)
            if not video:
                raise ImmichError(f"The video part of this live photo is missing on {client.name}")
            # The other server extracts it from the photo itself
            if not video.extracted:
                expected = video.checksum
                video.checksum = await client.download(video.id, photo.video_path, self._count_bytes)
                if video.checksum != expected and not video.external:
                    raise ImmichError(f"The video part of this live photo is damaged on {client.name}")
                photo.video = video
        if photo.path.exists():
            return
        if await client.download(asset.id, photo.path, self._count_bytes) != checksum:
            if asset.external:
                memory.forget(side.member.id, asset.id)
            raise ImmichError(f"The file on {client.name} does not match its checksum, it may be damaged")

    async def _still_listed(self, side: Side, asset: Asset, error: ImmichError) -> bool:
        """Someone may have removed the photo since the run started."""
        if error.status != 400:
            return True
        with suppress(ImmichError):
            return await side.client.find_in_album(side.member.album_id, asset.id) is not None
        return True

    async def _upload(self, side: Side, checksum: str, photo: Photo) -> None:
        client, asset, video = side.client, photo.asset, photo.video
        try:
            video_id = None
            if video:
                owned = (await client.owned([video.checksum])).get(video.checksum)
                if owned and owned.trashed:
                    raise self._in_trash(side)
                dates = video.created_at, video.modified_at
                video_id = (
                    owned.asset_id
                    if owned
                    else await client.upload(
                        photo.video_path, video.filename, *dates, hidden=True, on_bytes=self._count_bytes
                    )
                )
            asset_id = await client.upload(
                photo.path, asset.filename, asset.created_at, asset.modified_at, video_id, on_bytes=self._count_bytes
            )
        except ImmichError as error:
            self._problem(side, asset.filename, error, "can_write")
        else:
            await self._add(side, checksum, asset_id, asset.filename)

    async def _add(self, side: Side, checksum: str, asset_id: str, filename: str) -> None:
        side.waiting.append((checksum, asset_id, filename))
        if len(side.waiting) >= BATCH_SIZE:
            await finish(self._add_batch(side))

    async def _add_waiting(self) -> None:
        for side in self._sides.values():
            while side.waiting:
                await finish(self._add_batch(side))

    async def _add_batch(self, side: Side) -> None:
        batch, side.waiting = side.waiting[:BATCH_SIZE], side.waiting[BATCH_SIZE:]
        if not batch:
            return
        try:
            results = await side.client.add(side.member.album_id, [asset_id for _, asset_id, _ in batch])
        except ImmichError as error:
            for _, _, filename in batch:
                self._problem(side, filename, error, "can_write")
            return
        arrived = {}
        for checksum, asset_id, filename in batch:
            reason = results.get(asset_id, "unknown")
            if reason in (None, "duplicate"):
                arrived[asset_id] = Seen(checksum)
                self.result.added += reason is None
            else:
                error = ImmichError(f"{side.client.name} did not accept the photo in the album ({reason})")
                self._problem(side, filename, error)
        memory.save(side.member.id, arrived)
        side.count += len(arrived)
        side.cover = side.cover or next(iter(arrived), None)

    async def _each_photo(self, items: Iterable, work) -> None:
        queue = iter(items)

        async def worker() -> None:
            for item in queue:
                async with self._slots:
                    await work(item)

        async with asyncio.TaskGroup() as group:
            for _ in range(PARALLEL_PHOTOS):
                group.create_task(worker())

    async def _in_thread(self, work, *args) -> Any:
        """The thread cannot be stopped, so a cancelled run waits for it."""
        task = asyncio.create_task(asyncio.to_thread(work, *args))
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            await asyncio.wait([task])
            raise

    def _sources(self, checksum: str) -> list[Side]:
        return [side for side in self._sides.values() if side.can_read and checksum in side.source_ids]

    def _filename(self, checksum: str) -> str:
        side = next(side for side in self._sides.values() if checksum in side.source_ids)
        return side.assets[side.source_ids[checksum]].filename

    def _in_trash(self, side: Side) -> ImmichError:
        user = side.member.server.user_name
        return ImmichError(f"The photo is in the trash of {user} on {side.client.name}, restore it there to sync it")

    def _problem(self, side: Side, filename: str, error: ImmichError, blocks: str | None = None) -> None:
        if error.fatal and blocks:
            if not getattr(side, blocks):
                return
            setattr(side, blocks, False)
            self._save_member(side, error=str(error))
        self.result.fail(side.client.name, filename, str(error))

    def _save_member(self, side: Side, **values: str | int | None) -> None:
        with new_session.begin() as db:
            db.execute(update(Member).where(Member.id == side.member.id).values(values))
        self._bus.publish(self.sync_id)

    def _target_done(self, checksum: str) -> None:
        self._open_targets[checksum] -= 1
        if not self._open_targets[checksum]:
            self._report(done=self.progress.done + 1)

    def _count_bytes(self, count: int) -> None:
        self._report(bytes_done=self.progress.bytes_done + count)

    def _report(self, **changes: str | int | None) -> None:
        for name, value in changes.items():
            setattr(self.progress, name, value)
        if "phase" in changes or monotonic() - self._published >= PUBLISH_SECONDS:
            self._published = monotonic()
            self._bus.publish(self.sync_id)

    @staticmethod
    def _discard(photo: Photo) -> None:
        photo.path.unlink(missing_ok=True)
        photo.video_path.unlink(missing_ok=True)
