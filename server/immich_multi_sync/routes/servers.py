from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select

from immich_multi_sync.auth import require_session
from immich_multi_sync.crypto import decrypt, encrypt
from immich_multi_sync.db import new_session
from immich_multi_sync.immich import Immich, ImmichError, normalize_url
from immich_multi_sync.models import Member, Server, Sync
from immich_multi_sync.routes import get_or_404
from immich_multi_sync.schemas import AlbumOut, ServerCheckIn, ServerCheckOut, ServerIn, ServerOut, ServerPatch

IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif", "image/avif"}

router = APIRouter(prefix="/api/servers", dependencies=[Depends(require_session)])


def connect(request: Request, url: str, api_key: str, name: str | None = None) -> Immich:
    if not (api_key.isascii() and api_key.isprintable()):
        raise HTTPException(422, "This API key has characters that no key contains. Copy it again from Immich")
    return Immich(url, api_key, request.app.state.transport, name)


def saved_connection(request: Request, server_id: int) -> Immich:
    with new_session() as db:
        server = get_or_404(db, Server, server_id)
    return connect(request, server.url, decrypt(server.api_key), server.name)


def syncs_using(server_id: int) -> list[Sync]:
    with new_session() as db:
        used = select(Member.sync_id).where(Member.server_id == server_id)
        return list(db.scalars(select(Sync).where(Sync.id.in_(used)).order_by(Sync.name)))


def server_out(server: Server, sync_count: int) -> ServerOut:
    fields = {name: getattr(server, name) for name in ServerOut.model_fields if name != "sync_count"}
    return ServerOut(**fields, sync_count=sync_count)


async def verified_account(request: Request, url: str, api_key: str, server_id: int | None = None) -> dict:
    async with connect(request, url, api_key) as immich:
        found = await immich.check()
    if found.missing_permissions:
        raise HTTPException(422, f"The API key needs these permissions too: {', '.join(found.missing_permissions)}")
    with new_session() as db:
        same = select(Server.name).where(Server.url == url, Server.user_id == found.user_id, Server.id != server_id)
        if name := db.scalar(same):
            raise HTTPException(409, f"This account is already added as {name}")
    return {
        "url": url,
        "api_key": encrypt(api_key),
        "user_id": found.user_id,
        "user_name": found.user_name,
        "user_email": found.user_email,
        "version": found.version,
        "error": None,
    }


@router.get("")
async def list_servers() -> list[ServerOut]:
    count = select(func.count(Member.sync_id.distinct())).where(Member.server_id == Server.id).scalar_subquery()
    with new_session() as db:
        return [server_out(*row) for row in db.execute(select(Server, count).order_by(Server.name, Server.id))]


@router.post("/check")
async def check_server(data: ServerCheckIn, request: Request) -> ServerCheckOut:
    url = normalize_url(data.url)
    async with connect(request, url, data.api_key) as immich:
        found = await immich.check()
    return ServerCheckOut(
        url=url,
        version=found.version,
        user_name=found.user_name,
        user_email=found.user_email,
        missing_permissions=found.missing_permissions,
    )


@router.post("")
async def add_server(data: ServerIn, request: Request) -> ServerOut:
    account = await verified_account(request, normalize_url(data.url), data.api_key)
    with new_session() as db:
        server = Server(name=data.name, **account)
        db.add(server)
        db.commit()
    return server_out(server, 0)


@router.patch("/{server_id}")
async def change_server(server_id: int, data: ServerPatch, request: Request) -> ServerOut:
    with new_session() as db:
        server = get_or_404(db, Server, server_id)
    url = normalize_url(data.url) if data.url else server.url
    api_key = (data.api_key or "").strip()
    if urlsplit(url)[:2] != urlsplit(server.url)[:2] and not api_key:
        raise HTTPException(422, "Enter the API key again, because the address changed")
    account = {}
    if api_key or url != server.url:
        account = await verified_account(request, url, api_key or decrypt(server.api_key), server_id)
    with new_session() as db:
        server = get_or_404(db, Server, server_id)
        for field, value in account.items():
            setattr(server, field, value)
        if data.name:
            server.name = data.name
        db.commit()
    syncs = syncs_using(server_id)
    for sync in syncs:
        request.app.state.bus.publish(sync.id)
    return server_out(server, len(syncs))


@router.delete("/{server_id}", status_code=204)
async def delete_server(server_id: int) -> None:
    if syncs := syncs_using(server_id):
        names = ", ".join(sync.name for sync in syncs)
        raise HTTPException(409, f"This server is still used by {names}. Remove it there first")
    with new_session() as db:
        db.delete(get_or_404(db, Server, server_id))
        db.commit()


def save_error(server_id: int, error: str | None) -> None:
    with new_session() as db:
        if server := db.get(Server, server_id):
            server.error = error
            db.commit()


@router.get("/{server_id}/albums")
async def list_albums(server_id: int, request: Request) -> list[AlbumOut]:
    try:
        async with saved_connection(request, server_id) as immich:
            albums = await immich.albums()
    except ImmichError as error:
        save_error(server_id, str(error))
        raise
    save_error(server_id, None)
    return [AlbumOut.model_validate(album, from_attributes=True) for album in albums]


@router.get("/{server_id}/assets/{asset_id}/thumbnail")
async def thumbnail(
    server_id: int, asset_id: UUID, request: Request, size: Literal["thumbnail", "preview"] = "thumbnail"
) -> Response:
    with new_session() as db:
        server = get_or_404(db, Server, server_id)
    # One TLS connection for all covers
    connections, key = request.app.state.connections, (server.url, server.api_key)
    if key not in connections:
        connections[key] = saved_connection(request, server_id)
    try:
        content, content_type = await connections[key].thumbnail(str(asset_id), size)
    except ImmichError as error:
        if error.status != 404:
            raise
        raise HTTPException(404, "There is no preview of this photo") from None
    content_type = content_type.split(";")[0].strip().lower()
    if content_type not in IMAGE_TYPES:
        raise HTTPException(404, "There is no preview of this photo")
    return Response(content, media_type=content_type, headers={"Cache-Control": "private, max-age=86400"})
