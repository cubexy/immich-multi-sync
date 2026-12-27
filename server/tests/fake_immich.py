"""An Immich server in memory with the endpoints the sync uses, for tests and UI work.

Standalone with two servers full of albums: uv run python -m tests.fake_immich --port 9001
The second server gets the next port. --delay 0.5 makes every photo take that many seconds.
"""

import argparse
import asyncio
import base64
import hashlib
import math
import random
import struct
import zlib
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from email.parser import BytesParser
from email.policy import HTTP
from functools import cache
from uuid import uuid4

import httpx
import uvicorn
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

TAKEN = datetime(2026, 7, 1, 12, tzinfo=UTC)


class HttpError(Exception):
    def __init__(self, status: int, message: str):
        self.status = status
        self.message = message


@dataclass
class User:
    name: str
    quota: int | None = None
    id: str = field(default_factory=lambda: str(uuid4()))


@dataclass
class FakeAsset:
    owner: User
    content: bytes
    filename: str
    created: datetime = TAKEN
    external: bool = False
    visibility: str = "timeline"
    trashed: bool = False
    offline: bool = False
    live_video_id: str | None = None
    path: str = ""
    checksum: str = ""
    id: str = field(default_factory=lambda: str(uuid4()))

    def __post_init__(self):
        self.path = self.path or f"/data/upload/{self.owner.id}/{self.id}/{self.filename}"
        hashed = self.path.encode() if self.external else self.content
        self.checksum = self.checksum or base64.b64encode(hashlib.sha1(hashed).digest()).decode()


@dataclass
class FakeAlbum:
    name: str
    roles: dict[str, str]
    assets: dict[str, None] = field(default_factory=dict)
    id: str = field(default_factory=lambda: str(uuid4()))


@dataclass
class Fault:
    method: str
    path: str
    status: int | None
    message: str
    times: int


class FakeImmich:
    def __init__(self, host: str, version: tuple[int, int, int] = (4, 0, 1)):
        self.host = host
        self.version = version
        self.owner = User("Anna")
        self.sync_user = User("Sync")
        self.users = {user.id: user for user in (self.owner, self.sync_user)}
        self.key = f"key-of-{host}"
        self.permissions = ["all"]
        self.assets: dict[str, FakeAsset] = {}
        self.albums: dict[str, FakeAlbum] = {}
        self.requests: list[tuple[str, str]] = []
        self.faults: list[Fault] = []
        self.down = False
        self.delay = 0.0
        self.random_ties = False

    @property
    def url(self) -> str:
        return f"http://{self.host}"

    # What people do in Immich
    def album(self, name: str = "Holiday", role: str = "editor") -> FakeAlbum:
        album = FakeAlbum(name, {self.owner.id: "owner", self.sync_user.id: role})
        self.albums[album.id] = album
        return album

    def photo(self, album: FakeAlbum | None, content: bytes | str, filename: str = "", **options) -> FakeAsset:
        content = content.encode() if isinstance(content, str) else content
        filename = filename or f"{content[:20].decode(errors='ignore')}.jpg"
        asset = FakeAsset(options.pop("owner", self.owner), content, filename, **options)
        self.assets[asset.id] = asset
        if album:
            album.assets[asset.id] = None
        return asset

    def contents(self, album: FakeAlbum) -> list[str]:
        visible = (self.assets[id] for id in album.assets)
        return sorted(a.content.decode() for a in visible if not a.trashed and a.visibility != "hidden")

    def take_out(self, album: FakeAlbum, content: str) -> None:
        for id in [id for id in album.assets if self.assets[id].content == content.encode()]:
            del album.assets[id]

    def fail(self, method: str, path: str, status: int | None, message: str = "", times: int = 1_000_000) -> None:
        """Without a status the connection breaks."""
        self.faults.append(Fault(method, path, status, message, times))

    # HTTP
    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return
        request = Request(scope, receive)
        try:
            response = await self._answer(request)
        except HttpError as error:
            response = JSONResponse({"message": error.message}, error.status)
        await response(scope, receive, send)

    async def _answer(self, request: Request) -> Response:
        method, path = request.method, request.url.path.removeprefix("/api")
        self.requests.append((method, path))
        if self.down:
            raise httpx.ConnectError("Connection refused")
        for fault in self.faults:
            if fault.times and fault.method == method and fault.path in path:
                fault.times -= 1
                if fault.status is None:
                    raise httpx.ReadError("Connection reset")
                raise HttpError(fault.status, fault.message)
        major, minor, patch = self.version
        if path == "/server/version":
            return JSONResponse({"major": major, "minor": minor, "patch": patch, "prerelease": None})
        if request.headers.get("x-api-key") != self.key:
            raise HttpError(401, "Invalid API key")
        user = self.sync_user
        match method, path.strip("/").split("/"):
            case "GET", ["api-keys", "me"]:
                return JSONResponse({"id": str(uuid4()), "name": "Sync", "permissions": self.permissions})
            case "GET", ["users", "me"]:
                self._need("user.read")
                return JSONResponse(self._user(user))
            case "GET", ["albums"]:
                self._need("album.read")
                return JSONResponse([self._album(album) for album in self.albums.values() if user.id in album.roles])
            case "GET", ["albums", id]:
                self._need("album.read")
                return JSONResponse(self._album(self._open_album(id, "album.read")))
            case "PUT", ["albums", id, "assets"]:
                self._need("albumAsset.create")
                return self._add(self._open_album(id, "albumAsset.create"), (await request.json())["ids"])
            case "DELETE", ["albums", id, "assets"]:
                self._need("albumAsset.delete")
                return self._remove(self._open_album(id, "albumAsset.delete"), (await request.json())["ids"])
            case "POST", ["search", "metadata"]:
                self._need("asset.read")
                return self._search(await request.json())
            case "POST", ["assets", "bulk-upload-check"]:
                self._need("asset.upload")
                return self._bulk_check((await request.json())["assets"])
            case "POST", ["assets"]:
                self._need("asset.upload")
                return await self._upload(request)
            case "GET", ["assets", id]:
                self._need("asset.read")
                return JSONResponse(self._asset(self._open_asset(id, "asset.read")))
            case "GET", ["assets", id, "original"]:
                self._need("asset.download")
                asset = self._open_asset(id, "asset.download")
                await asyncio.sleep(self.delay)
                name = {"content-disposition": f"inline; filename*=UTF-8''{asset.filename}"}
                return Response(asset.content, media_type="application/octet-stream", headers=name)
            case "GET", ["assets", id, "thumbnail"]:
                self._need("asset.view")
                return Response(placeholder(self._open_asset(id, "asset.view").checksum), media_type="image/png")
        raise HttpError(404, f"Cannot {method} {path}")

    def _need(self, permission: str) -> None:
        if not {"all", permission} & set(self.permissions):
            raise HttpError(403, f"Missing required permission: {permission}")

    def _open_album(self, id: str, permission: str) -> FakeAlbum:
        album = self.albums.get(id)
        role = album and album.roles.get(self.sync_user.id)
        if not role or (role == "viewer" and permission != "album.read"):
            raise HttpError(400, f"Not found or no {permission} access")
        return album

    def _open_asset(self, id: str, permission: str) -> FakeAsset:
        if id not in self._reachable():
            raise HttpError(400, f"Not found or no {permission} access")
        return self.assets[id]

    def _reachable(self) -> set[str]:
        ids = {id for id, asset in self.assets.items() if asset.owner is self.sync_user}
        for album in self.albums.values():
            if self.sync_user.id in album.roles:
                shared = {id for id in album.assets if not self.assets[id].trashed}
                ids |= shared | {self.assets[id].live_video_id for id in shared}
        return ids

    def _add(self, album: FakeAlbum, ids: list[str]) -> Response:
        results = []
        reachable = self._reachable()
        for id in ids:
            if id in album.assets:
                results.append({"id": id, "success": False, "error": "duplicate"})
            elif id not in reachable:
                results.append({"id": id, "success": False, "error": "no_permission"})
            else:
                album.assets[id] = None
                results.append({"id": id, "success": True})
        return JSONResponse(results)

    def _remove(self, album: FakeAlbum, ids: list[str]) -> Response:
        results = []
        for id in ids:
            found = id in album.assets
            album.assets.pop(id, None)
            results.append({"id": id, "success": found} | ({} if found else {"error": "not_found"}))
        return JSONResponse(results)

    def _search(self, body: dict) -> Response:
        [album_id] = body["albumIds"]
        album = self._open_album(album_id, "album.read")
        found = [self.assets[id] for id in album.assets if body.get("id") in (None, id)]
        found = [a for a in found if a.visibility != "locked" and (body.get("withDeleted") or not a.trashed)]
        if self.random_ties:
            random.shuffle(found)
        else:
            found.sort(key=lambda asset: asset.id, reverse=True)
        found.sort(key=lambda asset: asset.created, reverse=True)
        page, size = body.get("page", 1), body.get("size", 250)
        items = found[(page - 1) * size : page * size]
        more = str(page + 1) if len(found) > page * size else None
        assets = {"total": len(items), "count": len(items), "items": [self._asset(a) for a in items], "nextPage": more}
        return JSONResponse({"assets": assets, "albums": {"total": 0, "count": 0, "items": [], "facets": []}})

    def _bulk_check(self, checks: list[dict]) -> Response:
        own = {asset.checksum: asset for asset in self.assets.values() if asset.owner is self.sync_user}
        results = []
        for check in checks:
            if asset := own.get(check["checksum"]):
                found = {"action": "reject", "reason": "duplicate", "assetId": asset.id, "isTrashed": asset.trashed}
                results.append({"id": check["id"]} | found)
            else:
                results.append({"id": check["id"], "action": "accept"})
        return JSONResponse({"results": results})

    async def _upload(self, request: Request) -> Response:
        head = f"content-type: {request.headers['content-type']}\r\n\r\n".encode()
        parts = BytesParser(policy=HTTP).parsebytes(head + await request.body()).iter_parts()
        form = {part.get_param("name", header="content-disposition"): part.get_payload(decode=True) for part in parts}
        content = form.pop("assetData")
        data = {name: value.decode() for name, value in form.items()}
        user = self.sync_user
        own = [asset for asset in self.assets.values() if asset.owner is user]
        if user.quota is not None and sum(len(asset.content) for asset in own) + len(content) > user.quota:
            raise HttpError(400, "Quota has been exceeded!")
        if video_id := data.get("livePhotoVideoId"):
            if video_id not in {asset.id for asset in own}:
                raise HttpError(400, "Not found or no asset.update access")
            if self.assets[video_id].visibility == "timeline":
                self.assets[video_id].visibility = "hidden"
        created = datetime.fromisoformat(data["fileCreatedAt"])
        asset = FakeAsset(user, content, data["filename"], created, live_video_id=video_id)
        asset.visibility = data.get("visibility", "timeline")
        for other in own:
            if other.checksum == asset.checksum:
                return JSONResponse({"id": other.id, "status": "duplicate"})
        self.assets[asset.id] = asset
        if content.startswith(b"motion"):
            self.extract_video(asset)
        return JSONResponse({"id": asset.id, "status": "created"}, 201)

    def extract_video(self, photo: FakeAsset) -> None:
        path = f"/data/encoded-video/{photo.owner.id}/{uuid4()}-MP.mp4"
        content = b"video in " + photo.content
        video = self.photo(None, content, "motion.mp4", owner=photo.owner, visibility="hidden", path=path)
        photo.live_video_id = video.id

    def _user(self, user: User) -> dict:
        return {"id": user.id, "name": user.name, "email": f"{user.name.lower()}@example.com"}

    def _album(self, album: FakeAlbum) -> dict:
        visible = [id for id in album.assets if not self.assets[id].trashed and self.assets[id].visibility != "hidden"]
        return {
            "id": album.id,
            "albumName": album.name,
            "description": "",
            "albumThumbnailAssetId": visible[0] if visible else None,
            "albumUsers": [{"user": self._user(self.users[id]), "role": role} for id, role in album.roles.items()],
            "assetCount": len(visible),
            "shared": True,
        }

    def _asset(self, asset: FakeAsset) -> dict:
        created = asset.created.isoformat(timespec="milliseconds").replace("+00:00", "Z")
        return {
            "id": asset.id,
            "ownerId": asset.owner.id,
            "libraryId": str(uuid4()) if asset.external else None,
            "type": "VIDEO" if asset.filename.lower().endswith((".mov", ".mp4")) else "IMAGE",
            "originalPath": asset.path,
            "originalFileName": asset.filename,
            "fileCreatedAt": created,
            "fileModifiedAt": created,
            "localDateTime": created,
            "isTrashed": asset.trashed,
            "isOffline": asset.offline,
            "visibility": asset.visibility,
            "livePhotoVideoId": asset.live_video_id,
            "checksum": asset.checksum,
        }


def transport(*servers: FakeImmich) -> httpx.ASGITransport:
    by_host = {server.host: server for server in servers}

    async def app(scope, receive, send):
        await by_host[dict(scope["headers"])[b"host"].decode()](scope, receive, send)

    return httpx.ASGITransport(app)


@cache
def placeholder(seed: str, size: int = 200) -> bytes:
    """A small landscape with sky, sun and hills as PNG."""
    pick = random.Random(seed)
    top, bottom, sun, near, far = pick.choice(
        [
            ((94, 129, 244), (253, 203, 160), (255, 241, 204), (38, 70, 83), (88, 129, 135)),
            ((28, 42, 96), (240, 128, 128), (255, 214, 165), (31, 28, 60), (92, 64, 110)),
            ((116, 199, 236), (226, 244, 250), (255, 255, 240), (45, 106, 79), (116, 170, 120)),
            ((250, 177, 160), (255, 234, 167), (255, 255, 255), (109, 76, 65), (188, 143, 105)),
            ((64, 145, 180), (190, 227, 219), (255, 230, 170), (20, 80, 100), (85, 150, 165)),
        ]
    )
    sun_x, sun_y, radius = pick.uniform(0.2, 0.8), pick.uniform(0.2, 0.5), pick.uniform(0.06, 0.12)
    shift, waves = pick.uniform(0, 6), pick.uniform(4, 8)
    far_line = [0.62 + 0.09 * math.sin(waves * x / size + shift) for x in range(size)]
    near_line = [0.78 + 0.07 * math.sin(waves * 0.7 * x / size + shift * 2) for x in range(size)]
    rows = []
    for y in range(size):
        height = y / size
        sky = bytes(round(a + (b - a) * height) for a, b in zip(top, bottom, strict=True))
        row = bytearray(b"\0")
        for x in range(size):
            if height > near_line[x]:
                row += bytes(near)
            elif height > far_line[x]:
                row += bytes(far)
            elif math.hypot(x / size - sun_x, height - sun_y) < radius:
                row += bytes(sun)
            else:
                row += sky
        rows.append(bytes(row))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(b"".join(rows)))
        + chunk(b"IEND", b"")
    )


def demo_servers(port: int, delay: float) -> list[FakeImmich]:
    home = FakeImmich(f"localhost:{port}")
    grandparents = FakeImmich(f"localhost:{port + 1}", version=(3, 4, 3))
    grandparents.owner.name = "Karl"
    shared = [f"birthday {number}" for number in range(12)]
    for server, albums in (
        (home, {"Summer in Norway": 48, "Family birthdays": 30, "Our garden": 17, "Skiing 2026": 64}),
        (grandparents, {"Photos from the family": 9, "Family birthdays": 12, "Trip to Lake Garda": 35}),
    ):
        server.delay = delay
        for name, count in albums.items():
            album = server.album(name, role="viewer" if name == "Skiing 2026" else "editor")
            for number in range(count):
                content = (
                    shared[number] if name == "Family birthdays" and number < 12 else f"{server.host} {name} {number}"
                )
                taken = TAKEN + timedelta(hours=number)
                server.photo(album, content.encode() * 5_000, f"IMG_{2041 + number}.JPG", created=taken)
    return [home, grandparents]


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=9001)
    parser.add_argument("--delay", type=float, default=0.3)
    options = parser.parse_args()
    servers = demo_servers(options.port, options.delay)
    for server in servers:
        print(f"\n{server.url}  API key: {server.key}  Immich {'.'.join(map(str, server.version))}")
        for album in server.albums.values():
            print(f"  {album.id}  {album.name} ({len(album.assets)}, {album.roles[server.sync_user.id]})")
    print(flush=True)
    apps = (uvicorn.Config(s, port=int(s.host.split(":")[1]), log_level="warning", lifespan="off") for s in servers)
    await asyncio.gather(*(uvicorn.Server(config).serve() for config in apps))


if __name__ == "__main__":
    asyncio.run(main())
