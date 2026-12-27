import asyncio
import base64
import hashlib
import logging
import os

import httpx
import pytest
import uvicorn

from immich_multi_sync import immich
from immich_multi_sync.events import EventBus
from immich_multi_sync.immich import Immich, ImmichError, normalize_url
from tests.fake_immich import FakeImmich, transport

pytestmark = pytest.mark.usefixtures("no_waiting")


@pytest.fixture
def server() -> FakeImmich:
    return FakeImmich("photos.example")


@pytest.fixture
async def client(server: FakeImmich):
    async with Immich(server.url, server.key, transport(server)) as client:
        yield client


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("https://photos.example.com", "https://photos.example.com"),
        (" https://photos.example.com/ ", "https://photos.example.com"),
        ("http://192.168.1.5:2283/api", "http://192.168.1.5:2283"),
        ("https://Photos.example.com/albums/0b1c?at=1#x", "https://photos.example.com"),
        ("photos.example.com", "https://photos.example.com"),
        ("nas:2283/photos", "https://nas:2283"),
        ("http://user:secret@nas", "http://nas"),
        ("http://[fd00::1]:2283/", "http://[fd00::1]:2283"),
    ],
)
def test_normalize_url(text: str, expected: str):
    assert normalize_url(text) == expected


@pytest.mark.parametrize("text", ["", "  ", "ftp://host", "https://", "http://host:port", "two words"])
def test_normalize_bad_url(text: str):
    with pytest.raises(ImmichError, match="Enter the address"):
        normalize_url(text)


async def test_check(server: FakeImmich, client: Immich):
    result = await client.check()
    assert (result.version, result.user_id, result.user_name) == ("4.0.1", server.sync_user.id, "Sync")
    assert (result.user_email, result.missing_permissions) == ("sync@example.com", [])


async def test_check_names_missing_permissions(server: FakeImmich, client: Immich):
    server.permissions = [name for name in immich.REQUIRED_PERMISSIONS if name not in ("user.read", "asset.upload")]
    result = await client.check()
    assert result.missing_permissions == ["asset.upload", "user.read"]


async def test_albums(server: FakeImmich, client: Immich):
    editable, visible = server.album("One"), server.album("Two", role="viewer")
    server.album("Private").roles.pop(server.sync_user.id)
    photo = server.photo(editable, "x")
    one, two = await client.albums()
    assert (one.id, one.name, one.owner_name, one.asset_count) == (editable.id, "One", "Anna", 1)
    assert (one.cover_asset_id, one.can_edit) == (photo.id, True)
    assert (two.id, two.cover_asset_id, two.can_edit) == (visible.id, None, False)
    assert await client.album(editable.id) == one
    data, media_type = await client.thumbnail(photo.id, "preview")
    assert data.startswith(b"\x89PNG") and media_type == "image/png"


@pytest.mark.parametrize(
    ("status", "message", "expected", "tries"),
    [
        (None, "", "The connection to photos.example was interrupted", 3),
        (400, "Not found or no album.read access", "no longer shared with the sync user", 1),
        (401, "Invalid API key", "photos.example rejected the API key", 1),
        (403, "Missing required permission: album.read", "lacks the permission album.read", 1),
        (429, "", "photos.example is too busy right now", 3),
        (500, "Internal server error", "refused the request: Internal server error", 1),
        (502, "", "photos.example did not answer", 3),
        (504, "", "took too long to answer", 3),
    ],
)
async def test_errors(server: FakeImmich, client: Immich, status, message, expected, tries):
    server.fail("GET", "/albums/", status, message)
    with pytest.raises(ImmichError, match=expected):
        await client.album("some-album")
    assert sum(path.startswith("/albums/") for _, path in server.requests) == tries


async def test_unreachable(server: FakeImmich, client: Immich):
    server.down = True
    with pytest.raises(ImmichError, match="photos.example did not answer") as error:
        await client.check()
    assert error.value.fatal


async def test_short_outage_is_not_noticed(server: FakeImmich, client: Immich):
    server.fail("GET", "/albums", 503, times=2)
    assert await client.albums() == []


async def test_check_answers_quickly(server: FakeImmich, client: Immich, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(immich, "RETRY_DELAYS", [60])
    server.down = True
    with pytest.raises(ImmichError, match="did not answer"):
        await asyncio.wait_for(client.check(), 5)
    assert len(server.requests) == 1


async def test_silent_server_is_not_called_something_else(server: FakeImmich, client: Immich):
    server.fail("GET", "/server/version", None)
    with pytest.raises(ImmichError, match="The connection to photos.example was interrupted"):
        await client.check()


async def test_huge_thumbnail_is_not_read_to_the_end():
    sent = 0

    async def body():
        nonlocal sent
        while True:
            sent += 1024**2
            yield bytes(1024**2)

    transport = httpx.MockTransport(lambda _: httpx.Response(200, content=body()))
    async with Immich("https://photos.example", "key", transport) as client:
        with pytest.raises(ImmichError, match="too large"):
            await client.thumbnail("asset", "preview")
    assert sent <= 12 * 1024**2


async def test_old_server(server: FakeImmich, client: Immich):
    server.version = (2, 7, 5)
    with pytest.raises(ImmichError, match="runs Immich 2.7.5, but version 3 or newer is needed"):
        await client.check()


@pytest.mark.parametrize("answer", [httpx.Response(200, text="<html>Welcome</html>"), httpx.Response(404)])
async def test_something_else_answers(answer: httpx.Response):
    async with Immich("https://blog.example", "key", httpx.MockTransport(lambda _: answer)) as client:
        with pytest.raises(ImmichError, match="There is no Immich server at https://blog.example"):
            await client.check()


async def test_key_does_not_follow_redirects(caplog: pytest.LogCaptureFixture):
    caplog.set_level(logging.WARNING)
    asked = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.host)
        return httpx.Response(301, headers={"location": "https://other.example/api/server/version"})

    async with Immich("https://photos.example", "secret", httpx.MockTransport(answer)) as client:
        with pytest.raises(ImmichError, match="redirects to https://other.example, use that address") as error:
            await client.check()
    assert asked == ["photos.example"]
    assert "secret" not in str(error.value) + caplog.text


async def test_transfers_stream_without_blocking(tmp_path, monkeypatch: pytest.MonkeyPatch):
    """Real sockets. The loop has to turn often enough, measured in bytes because a busy machine is slow."""
    size = 100 * 1024**2
    monkeypatch.setattr(immich, "MIN_FREE_BYTES", 0)
    block = os.urandom(1024**2)
    received = 0
    largest = 0

    async def app(scope, receive, send):
        nonlocal received, largest
        if scope["method"] == "GET":
            await send(
                {
                    "type": "http.response.start",
                    "status": 200,
                    "headers": [(b"content-length", str(size).encode())],
                }
            )
            for _ in range(size // len(block)):
                await send({"type": "http.response.body", "body": block, "more_body": True})
            await send({"type": "http.response.body", "body": b""})
            return
        more = True
        while more:
            message = await receive()
            more = message.get("more_body", False)
            received += len(message.get("body", b""))
            largest = max(largest, len(message.get("body", b"")))
        await send({"type": "http.response.start", "status": 201, "headers": [(b"content-type", b"application/json")]})
        await send({"type": "http.response.body", "body": b'{"id": "new", "status": "created"}'})

    server = uvicorn.Server(uvicorn.Config(app, port=0, log_level="warning", lifespan="off"))
    serving = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.01)
    port = server.servers[0].sockets[0].getsockname()[1]

    counted = []
    most_per_turn = 0

    async def heartbeat():
        nonlocal most_per_turn
        while True:
            before = len(counted)
            await asyncio.sleep(0)
            most_per_turn = max(most_per_turn, sum(counted[before:]))

    beating = asyncio.create_task(heartbeat())
    path = tmp_path / "video.mp4"
    async with Immich(f"http://127.0.0.1:{port}", "key") as client:
        checksum = await client.download("asset", path, counted.append)
        await client.upload(path, "video.mp4", "2026-01-01T00:00:00Z", "2026-01-01T00:00:00Z", on_bytes=counted.append)
    beating.cancel()
    server.should_exit = True
    await serving

    expected = hashlib.sha1(usedforsecurity=False)
    for _ in range(size // len(block)):
        expected.update(block)
    assert checksum == base64.b64encode(expected.digest()).decode()
    assert path.stat().st_size == sum(counted) / 2 == size
    assert size < received < size + 10_000
    assert max(counted) < 1024**2 and largest < 1024**2
    assert 0 < most_per_turn < 8 * 1024**2


async def test_full_disk(server: FakeImmich, client: Immich, tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(immich, "MIN_FREE_BYTES", 10**18)
    photo = server.photo(server.album(), "x")
    with pytest.raises(ImmichError, match="not enough free disk space"):
        await client.download(photo.id, tmp_path / "file")


async def test_slow_listener_gets_each_sync_once():
    bus = EventBus()
    async with bus.subscribe() as slow, bus.subscribe() as fast:
        for _ in range(1000):
            bus.publish(1)
            assert await fast.get() == 1
        bus.publish(2)
        assert (slow.get_nowait(), slow.get_nowait(), slow.empty()) == (1, 2, True)
    bus.publish(3)
    assert fast.qsize() == 1
