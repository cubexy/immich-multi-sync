import asyncio

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from immich_multi_sync.auth import require_session
from immich_multi_sync.db import new_session, now
from immich_multi_sync.immich import Album
from immich_multi_sync.models import Member, Run, Server, Sync
from immich_multi_sync.routes import get_or_404
from immich_multi_sync.routes.servers import saved_connection
from immich_multi_sync.schemas import (
    MemberIn,
    MemberOut,
    PreviewIn,
    PreviewOut,
    RunDetail,
    RunOut,
    SyncIn,
    SyncOut,
    SyncPatch,
)

router = APIRouter(prefix="/api/syncs", dependencies=[Depends(require_session)])


def load_syncs(manager, sync_id: int | None = None) -> list[SyncOut]:
    syncs = select(Sync).options(selectinload(Sync.members).joinedload(Member.server)).order_by(Sync.name, Sync.id)
    newest = select(func.max(Run.id)).group_by(Run.sync_id)
    if sync_id is not None:
        syncs, newest = syncs.where(Sync.id == sync_id), newest.where(Run.sync_id == sync_id)
    with new_session() as db:
        last_runs = {run.sync_id: run for run in db.scalars(select(Run).where(Run.id.in_(newest)))}
        return [sync_out(sync, last_runs.get(sync.id), manager) for sync in db.scalars(syncs)]


def sync_out(sync: Sync, last_run: Run | None, manager) -> SyncOut:
    return SyncOut(
        id=sync.id,
        name=sync.name,
        enabled=sync.enabled,
        interval_minutes=sync.interval_minutes,
        mirror_removals=sync.mirrors_now,
        mirror_until=sync.mirror_until if sync.mirrors_now else None,
        last_checked_at=sync.last_checked_at,
        next_run_at=sync.next_run_at,
        members=[
            MemberOut(
                id=member.id,
                server_id=member.server_id,
                server_name=member.server.name,
                album_id=member.album_id,
                album_name=member.album_name,
                album_url=f"{member.server.url}/albums/{member.album_id}",
                cover_asset_id=member.cover_asset_id,
                asset_count=member.asset_count,
                mode=member.mode,
                error=member.error,
            )
            for member in sync.members
        ],
        last_run=last_run and RunOut.model_validate(last_run),
        progress=manager.progress(sync.id),
    )


def load_sync(manager, sync_id: int) -> SyncOut:
    syncs = load_syncs(manager, sync_id)
    if not syncs:
        raise HTTPException(404, "This sync does not exist anymore")
    return syncs[0]


async def check_members(
    request: Request, members: list[MemberIn], known_modes: dict[tuple[int, str], str] | None = None
) -> dict[tuple[int, str], Album]:
    """Returns the albums that had to be looked up, which are the new ones and those that newly receive."""
    with new_session() as db:
        ids = {member.server_id for member in members}
        servers = {server.id: server for server in db.scalars(select(Server).where(Server.id.in_(ids)))}
    if ids - servers.keys():
        raise HTTPException(422, "One of the servers does not exist anymore. Choose another one")
    if len({(servers[member.server_id].url, member.album_id) for member in members}) < len(members):
        raise HTTPException(422, "The same album is in this sync twice. Choose a different one")
    if all(member.mode == "receive" for member in members):
        raise HTTPException(422, "No album sends photos. At least one has to")
    if all(member.mode == "send" for member in members):
        raise HTTPException(422, "No album receives photos. At least one has to")

    async def look_up(member: MemberIn) -> Album:
        async with saved_connection(request, member.server_id) as immich:
            album = await immich.album(member.album_id)
        if member.mode != "send" and not album.can_edit:
            raise HTTPException(
                422,
                f"{album.name} on {servers[member.server_id].name} is shared as Viewer, so it cannot receive photos. "
                "Change the role to Editor in Immich or let this album only send",
            )
        return album

    known = known_modes or {}
    wanted = {
        (member.server_id, member.album_id): member
        for member in members
        if (before := known.get((member.server_id, member.album_id))) is None
        or (before == "send" and member.mode != "send")
    }
    albums = await asyncio.gather(*map(look_up, wanted.values()))
    return dict(zip(wanted, albums, strict=True))


def new_member(member: MemberIn, album: Album) -> Member:
    return Member(
        server_id=member.server_id,
        album_id=member.album_id,
        album_name=album.name,
        cover_asset_id=album.cover_asset_id,
        asset_count=album.asset_count,
        mode=member.mode,
    )


@router.get("")
async def list_syncs(request: Request) -> list[SyncOut]:
    return load_syncs(request.app.state.manager)


@router.post("")
async def add_sync(data: SyncIn, request: Request) -> SyncOut:
    manager = request.app.state.manager
    albums = await check_members(request, data.members)
    with new_session() as db:
        sync = Sync(**data.model_dump(exclude={"members"}))
        sync.members = [new_member(member, albums[member.server_id, member.album_id]) for member in data.members]
        db.add(sync)
        db.commit()
    manager.run_now(sync.id)
    request.app.state.bus.publish(sync.id)
    return load_sync(manager, sync.id)


@router.post("/preview")
async def preview(data: PreviewIn, request: Request) -> PreviewOut:
    await check_members(request, data.members)
    return await request.app.state.manager.preview(data.members)


@router.get("/{sync_id}")
async def get_sync(sync_id: int, request: Request) -> SyncOut:
    return load_sync(request.app.state.manager, sync_id)


@router.patch("/{sync_id}")
async def change_sync(sync_id: int, data: SyncPatch, request: Request) -> SyncOut:
    manager = request.app.state.manager
    before = load_sync(manager, sync_id)
    modes = {(member.server_id, member.album_id): member.mode for member in before.members}
    new_modes = {(member.server_id, member.album_id): member.mode for member in data.members or before.members}
    albums = await check_members(request, data.members, modes) if data.members else {}
    resumed = data.enabled is True and not before.enabled
    mirror_changed = data.mirror_removals not in (None, before.mirror_removals)
    restart = data.enabled is False or resumed or mirror_changed or new_modes != modes
    was_running = manager.progress(sync_id) is not None
    if restart:
        await manager.cancel(sync_id)
    with new_session() as db:
        sync = get_or_404(db, Sync, sync_id)
        for field, value in data.model_dump(exclude={"members", "mirror_until"}, exclude_none=True).items():
            setattr(sync, field, value)
        if data.mirror_removals is not None:
            sync.mirror_until = data.mirror_until
        if data.members:
            known = {(member.server_id, member.album_id): member for member in sync.members}
            for member in data.members:
                key = (member.server_id, member.album_id)
                if key in known:
                    known[key].mode = member.mode
                else:
                    known[key] = new_member(member, albums[key])
            sync.members = [known[key] for key in new_modes]
        if not sync.enabled:
            sync.next_run_at = None
        elif data.interval_minutes or data.mirror_removals is not None:
            sync.next_run_at = sync.next_run(sync.last_checked_at or now())
        db.commit()
    if restart and sync.enabled and (was_running or resumed or new_modes != modes):
        manager.run_now(sync_id)
    request.app.state.bus.publish(sync_id)
    return load_sync(manager, sync_id)


@router.delete("/{sync_id}", status_code=204)
async def delete_sync(sync_id: int, request: Request) -> None:
    load_sync(request.app.state.manager, sync_id)
    await request.app.state.manager.cancel(sync_id)
    with new_session() as db:
        db.delete(get_or_404(db, Sync, sync_id))
        db.commit()
    request.app.state.bus.publish(sync_id)


@router.post("/{sync_id}/run", status_code=202)
async def run_sync(sync_id: int, request: Request) -> None:
    load_sync(request.app.state.manager, sync_id)
    request.app.state.manager.run_now(sync_id)
    request.app.state.bus.publish(sync_id)


@router.post("/{sync_id}/stop", status_code=204)
async def stop_run(sync_id: int, request: Request) -> None:
    load_sync(request.app.state.manager, sync_id)
    await request.app.state.manager.cancel(sync_id)
    request.app.state.bus.publish(sync_id)


@router.get("/{sync_id}/runs")
async def list_runs(sync_id: int) -> list[RunOut]:
    with new_session() as db:
        get_or_404(db, Sync, sync_id)
        runs = db.scalars(select(Run).where(Run.sync_id == sync_id).order_by(Run.id.desc()).limit(50))
        return [RunOut.model_validate(run) for run in runs]


@router.get("/{sync_id}/runs/{run_id}")
async def get_run(sync_id: int, run_id: int) -> RunDetail:
    with new_session() as db:
        run = get_or_404(db, Run, run_id)
        if run.sync_id != sync_id:
            raise HTTPException(404, "This run does not exist anymore")
        return RunDetail.model_validate(run)
