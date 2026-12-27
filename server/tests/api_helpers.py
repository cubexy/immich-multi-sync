from datetime import UTC, datetime
from types import SimpleNamespace

import httpx
import pyotp
import pytest
from argon2 import PasswordHasher

from immich_multi_sync import auth, config, crypto, immich, main, security
from immich_multi_sync.schemas import PreviewMember, PreviewOut, Progress

PASSWORD = "correct horse"
HOME, AWAY = "https://home.example", "https://away.example"
EDITOR, VIEWER = "album-editor", "album-viewer"
COVER = "11111111-1111-4111-8111-111111111111"


class Clock:
    def __init__(self):
        self.now = 1_800_000_000.0

    def time(self) -> float:
        return self.now

    monotonic = time


class Manager:
    def __init__(self, bus, transport):
        self.calls = []
        self.running = {}

    async def start(self): ...

    async def stop(self): ...

    def run_now(self, sync_id):
        self.calls.append(("run", sync_id))

    async def cancel(self, sync_id):
        self.calls.append(("cancel", sync_id))
        self.running.pop(sync_id, None)

    def progress(self, sync_id):
        return self.running.get(sync_id)

    def pretend_running(self, sync_id):
        self.running[sync_id] = Progress(phase="copying", done=1, total=3)

    async def preview(self, members):
        return PreviewOut(
            members=[
                PreviewMember(server_id=m.server_id, album_id=m.album_id, asset_count=2, will_receive=1)
                for m in members
            ]
        )


class Servers:
    """Answers for every Immich server. Keys look like "anna" or "anna-limited"."""

    def __init__(self):
        self.requests = []
        self.down = set()
        self.version = 4
        self.thumbnail = (b"picture", "image/webp")
        self.thumbnail_size = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        key = request.headers["x-api-key"]
        self.requests.append((request.url.host, request.url.path, key))
        if request.url.host in self.down:
            raise httpx.ConnectError("refused")
        user = {"id": f"user-{key.split('-')[0]}", "name": key.title(), "email": f"{key}@example.com"}
        match request.url.path.removeprefix("/api").split("/")[1:]:
            case ["server", "version"]:
                return httpx.Response(200, json={"major": self.version, "minor": 1, "patch": 0})
            case _ if key == "wrong":
                return httpx.Response(401, json={"message": "Invalid API key"})
            case ["api-keys", "me"]:
                limited = ["user.read", "album.read"]
                return httpx.Response(200, json={"permissions": limited if "limited" in key else ["all"]})
            case ["users", "me"]:
                return httpx.Response(200, json=user)
            case ["albums"]:
                return httpx.Response(200, json=[self.album(EDITOR, user), self.album(VIEWER, user)])
            case ["albums", album_id] if album_id != "gone":
                return httpx.Response(200, json=self.album(album_id, user))
            case ["assets", _, "thumbnail"]:
                self.thumbnail_size = request.url.params["size"]
                content, content_type = self.thumbnail
                return httpx.Response(200, content=content, headers={"content-type": content_type})
        return httpx.Response(404, json={"message": "Not found"})

    def album(self, album_id, user):
        owner = {"id": "owner", "name": "Olga"}
        role = "viewer" if album_id == VIEWER else "editor"
        return {
            "id": album_id,
            "albumName": album_id.title(),
            "assetCount": 2,
            "albumThumbnailAssetId": COVER,
            "albumUsers": [{"user": owner, "role": "owner"}, {"user": user, "role": role}],
        }


def code(secret: str, clock: Clock, steps: int = 0) -> str:
    return pyotp.TOTP(secret).at(int(clock.now) + 30 * steps)


async def set_up(client: httpx.AsyncClient, clock: Clock) -> str:
    secret = (await client.post("/api/auth/setup/totp", json={"password": PASSWORD})).json()["secret"]
    body = {"password": PASSWORD, "code": code(secret, clock)}
    assert (await client.post("/api/auth/setup", json=body)).status_code == 204
    clock.now += 30
    return secret


@pytest.fixture
def clock(monkeypatch):
    clock = Clock()
    for module in (auth, security):
        monkeypatch.setattr(module, "time", clock)
    monkeypatch.setattr(auth, "now", lambda: datetime.fromtimestamp(clock.now, UTC))
    return clock


@pytest.fixture
def folders(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(config, "WEB_DIR", tmp_path / "web")
    monkeypatch.setattr(config, "SECRET_KEY", None)
    monkeypatch.setattr(auth, "hasher", PasswordHasher(time_cost=1, memory_cost=8, parallelism=1))
    monkeypatch.setattr(immich, "RETRY_DELAYS", [])
    crypto.fernet.cache_clear()
    yield
    crypto.fernet.cache_clear()


@pytest.fixture
async def api(folders, monkeypatch, clock):
    monkeypatch.setattr(main, "SyncManager", Manager)
    servers = Servers()
    app = main.create_app(httpx.MockTransport(servers))
    async with app.router.lifespan_context(app):

        def client(address="198.51.100.7", base_url="http://sync.test"):
            transport = httpx.ASGITransport(app, client=(address, 1), raise_app_exceptions=False)
            return httpx.AsyncClient(transport=transport, base_url=base_url)

        published = []
        monkeypatch.setattr(app.state.bus, "publish", published.append)
        yield SimpleNamespace(
            app=app, client=client, servers=servers, manager=app.state.manager, clock=clock, published=published
        )


@pytest.fixture
async def client(api):
    """A browser that is logged in."""
    async with api.client() as client:
        client.secret = await set_up(client, api.clock)
        yield client
