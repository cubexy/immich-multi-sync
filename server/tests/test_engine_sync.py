import asyncio
import logging
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select, update

from immich_multi_sync import config, immich
from immich_multi_sync.crypto import encrypt
from immich_multi_sync.db import new_session, now
from immich_multi_sync.engine import manager as manager_module
from immich_multi_sync.engine import runner
from immich_multi_sync.engine.manager import SyncManager
from immich_multi_sync.events import EventBus
from immich_multi_sync.immich import ImmichError
from immich_multi_sync.models import Copy, Member, Run, Server, Sync
from immich_multi_sync.schemas import MemberIn
from tests.fake_immich import TAKEN, FakeAlbum, FakeImmich, transport

pytestmark = pytest.mark.usefixtures("database", "no_waiting")

WRITES = ("PUT", "DELETE")


class World:
    """Two servers, home and away, with one album each unless a test asks for more."""

    def __init__(self, *modes: str, mirror: bool = False):
        self.servers = [FakeImmich(host) for host in ("home", "away", "third", "fourth")[: len(modes)]]
        self.albums = [server.album() for server in self.servers]
        self.bus = EventBus()
        self.manager = SyncManager(self.bus, transport(*self.servers))
        with new_session.begin() as db:
            for server in self.servers:
                values = {"user_id": "", "user_name": "Sync", "user_email": "", "version": ""}
                db.add(Server(name=server.host, url=server.url, api_key=encrypt(server.key), **values))
            db.flush()
            sync = Sync(name="Holiday", interval_minutes=15, mirror_removals=mirror)
            sync.members = [
                Member(server_id=number, album_id=album.id, album_name="", mode=mode)
                for number, (album, mode) in enumerate(zip(self.albums, modes, strict=True), 1)
            ]
            db.add(sync)

    async def start(self) -> asyncio.Task:
        self.manager.run_now(1)
        return self.manager._tasks[1]

    async def run(self) -> Run | None:
        """The run that is in the history afterwards, None if it changed nothing."""
        with new_session() as db:
            before = {run.id: run.finished_at for run in db.scalars(select(Run))}
        await asyncio.wait([await self.start()])
        latest = self.runs()[:1]
        return latest[0] if latest and before.get(latest[0].id) != latest[0].finished_at else None

    def runs(self) -> list[Run]:
        with new_session() as db:
            runs = db.scalars(select(Run).order_by(Run.id.desc())).all()
            for run in runs:
                run.issues  # noqa: B018
            return list(runs)

    def sync(self) -> Sync:
        with new_session() as db:
            sync = db.get_one(Sync, 1)
            for member in sync.members:
                member.server  # noqa: B018
            return sync

    def change(self, **values) -> None:
        with new_session.begin() as db:
            db.execute(update(Sync).values(values))

    def contents(self) -> list[list[str]]:
        return [server.contents(album) for server, album in zip(self.servers, self.albums, strict=True)]

    def writes(self, number: int) -> int:
        requests = self.servers[number].requests
        return sum(method in WRITES or (method, path) == ("POST", "/assets") for method, path in requests)


async def test_both_ways():
    world = World("both", "both")
    (home, away), (here, there) = world.servers, world.albums
    taken = TAKEN - timedelta(days=400, milliseconds=5)
    home.photo(here, "one", 'Ünsere "Reise".jpg', created=taken)
    home.photo(here, "shared")
    away.photo(there, "shared")
    away.photo(there, "two")
    away.photo(None, "private")

    run = await world.run()

    assert (run.status, run.added, run.removed, run.failed, run.error) == ("success", 2, 0, 0, None)
    assert world.contents() == [["one", "shared", "two"]] * 2
    [copy] = [asset for asset in away.assets.values() if asset.content == b"one"]
    assert (copy.filename, copy.created, copy.owner) == ('Ünsere "Reise".jpg', taken, away.sync_user)
    sync = world.sync()
    assert sync.next_run_at - sync.last_checked_at == timedelta(minutes=15)
    assert [(member.asset_count, member.album_name, member.error) for member in sync.members] == [
        (3, "Holiday", None)
    ] * 2
    assert sync.members[0].server.version == "4.0.1"
    assert list((config.DATA_DIR / "tmp").iterdir()) == []

    writes = world.writes(0), world.writes(1)
    assert await world.run() is None
    assert (world.writes(0), world.writes(1)) == writes
    assert world.sync().last_checked_at > sync.last_checked_at


async def test_modes():
    world = World("send", "receive", "both")
    for server, album in zip(world.servers, world.albums, strict=True):
        server.photo(album, f"from {server.host}")

    await world.run()

    assert world.contents() == [
        ["from home"],
        ["from away", "from home", "from third"],
        ["from home", "from third"],
    ]
    assert world.writes(0) == 0


async def test_library_is_used_before_uploading():
    world = World("both", "both")
    (home, away), (here, there) = world.servers, world.albums
    for number in range(60):
        home.photo(here, f"photo {number}")
        away.photo(None, f"photo {number}", owner=away.sync_user)

    run = await world.run()

    assert run.added == 60
    assert world.contents()[0] == world.contents()[1]
    assert not any(path.endswith("/original") for _, path in home.requests)
    assert ("POST", "/assets") not in away.requests
    assert away.requests.count(("PUT", f"/albums/{there.id}/assets")) == 3


async def test_photo_in_the_trash_is_reported():
    world = World("both", "both")
    (home, away), (here, _) = world.servers, world.albums
    home.photo(here, "x")
    trashed = away.photo(None, "x", owner=away.sync_user, trashed=True)

    run = await world.run()

    assert (run.status, run.added, run.failed) == ("partial", 0, 1)
    assert "is in the trash of Sync on away" in run.issues[0].message
    assert world.contents() == [["x"], []]
    trashed.trashed = False
    assert (await world.run()).status == "success"
    assert world.contents() == [["x"], ["x"]]


@pytest.mark.parametrize("mirror", [False, True])
async def test_removal_by_hand(mirror: bool):
    world = World("both", "both", "receive", mirror=mirror)
    (home, away, _), (here, there, _) = world.servers, world.albums
    home.photo(here, "keep")
    original = home.photo(here, "x")
    await world.run()

    away.take_out(there, "x")
    run = await world.run()

    expected = [["keep"]] * 3 if mirror else [["keep", "x"], ["keep"], ["keep", "x"]]
    assert world.contents() == expected
    assert (run.removed if run else 0) == (2 if mirror else 0)
    assert await world.run() is None
    assert world.contents() == expected
    assert original.id in home.assets and not original.trashed

    # Someone adds it again
    home.take_out(here, "x")
    await world.run()
    here.assets[original.id] = None
    await world.run()
    assert world.contents() == [["keep", "x"]] * 3


async def test_mirroring_ends_by_itself():
    world = World("both", "both", mirror=True)
    (home, _), (here, there) = world.servers, world.albums
    home.photo(here, "first")
    home.photo(here, "second")
    world.change(interval_minutes=1440, mirror_until=now() + timedelta(hours=1))
    await world.run()
    assert timedelta(minutes=58) < world.sync().next_run_at - now() < timedelta(minutes=59, seconds=1)

    home.take_out(here, "first")
    world.change(mirror_until=now() + timedelta(seconds=30))
    assert (await world.run()).removed == 1
    assert world.sync().next_run_at - now() > timedelta(hours=23)

    home.take_out(here, "second")
    world.change(mirror_until=now() - timedelta(seconds=1))
    assert await world.run() is None
    assert len(there.assets) == 1


async def test_removal_in_receiving_album_stays_local():
    world = World("send", "receive", mirror=True)
    (home, away), (here, there) = world.servers, world.albums
    home.photo(here, "x")
    away.photo(there, "own")
    await world.run()
    away.take_out(there, "x")
    away.take_out(there, "own")
    assert await world.run() is None
    assert world.contents() == [["x"], []]


async def test_removal_is_repeated_until_it_worked():
    world = World("both", "both", "both", mirror=True)
    (home, away, third), (here, _, _) = world.servers, world.albums
    home.photo(here, "x")
    await world.run()

    home.take_out(here, "x")
    third.down = True
    away.fail("DELETE", "/assets", None, times=3)
    run = await world.run()
    assert (run.status, run.removed, run.error) == ("partial", 0, "third did not answer")
    assert world.contents() == [[], ["x"], ["x"]]
    third.down = False
    assert (await world.run()).removed == 2
    assert world.contents() == [[], [], []]


async def test_mirror_waits_for_a_second_look(monkeypatch: pytest.MonkeyPatch):
    world = World("both", "both", mirror=True)
    (home, away), (here, _) = world.servers, world.albums
    for number in range(40):
        home.photo(here, f"photo {number}")
    await world.run()
    home.random_ties = away.random_ties = True
    monkeypatch.setattr(immich, "PAGE_SIZE", 7)
    monkeypatch.setattr(runner, "EXTRA_LISTINGS", 0)
    for _ in range(5):
        assert await world.run() is None
    assert len(world.contents()[0]) == len(world.contents()[1]) == 40


async def test_skipped_new_photo_does_not_undo_a_removal():
    world = World("both", "both", mirror=True)
    (home, away), (here, there) = world.servers, world.albums
    home.photo(here, "x")
    await world.run()

    second = home.photo(here, "x")
    away.take_out(there, "x")
    original, skipped = home._search, []

    def search(body: dict):
        if skipped:
            return original(body)
        skipped.append(second.id)
        del here.assets[second.id]
        try:
            return original(body)
        finally:
            here.assets[second.id] = None

    home._search = search
    assert (await world.run()).removed == 2
    assert skipped == [second.id]
    assert await world.run() is None
    assert world.contents() == [[], []]


async def test_external_library():
    world = World("both", "both")
    (home, away), (here, there) = world.servers, world.albums
    home.photo(here, "both have it", external=True)
    away.photo(there, "both have it", external=True)
    away.photo(there, "only away", external=True)
    unknown = home.photo(here, "library has it", external=True)
    away.photo(None, "library has it", owner=away.sync_user)

    run = await world.run()

    assert (run.status, run.added) == ("success", 2)
    assert world.contents() == [["both have it", "library has it", "only away"]] * 2
    downloads = [path for server in world.servers for _, path in server.requests if path.endswith("/original")]
    assert len(downloads) == len(set(downloads)) == 4
    with new_session() as db:
        [row] = db.scalars(select(Copy).where(Copy.asset_id == unknown.id))
    assert row.checksum != unknown.checksum and row.in_album
    assert await world.run() is None
    assert all(path in downloads for _, path in home.requests if path.endswith("/original"))


async def test_unplugged_external_library_is_not_a_removal():
    world = World("both", "both", mirror=True)
    (home, away), (here, there) = world.servers, world.albums
    photo = home.photo(here, "x", external=True)
    await world.run()
    photo.trashed = photo.offline = True
    assert await world.run() is None
    assert away.contents(there) == ["x"]
    photo.trashed = photo.offline = False
    assert await world.run() is None
    photo.trashed = True
    assert (await world.run()).removed == 1


async def test_live_photo():
    world = World("both", "both")
    (home, away), (here, there) = world.servers, world.albums
    video = home.photo(None, "moving", "IMG_1.MOV", visibility="hidden")
    home.photo(here, "still", "IMG_1.HEIC", live_video_id=video.id)

    assert (await world.run()).added == 1

    assert away.contents(there) == ["still"]
    [still] = [away.assets[id] for id in there.assets]
    copied = away.assets[still.live_video_id]
    assert (copied.content, copied.filename, copied.visibility) == (b"moving", "IMG_1.MOV", "hidden")
    assert await world.run() is None


async def test_live_photo_video_survives_a_failed_photo():
    world = World("both", "both")
    (home, away), (here, _) = world.servers, world.albums
    video = home.photo(None, "moving", "IMG_1.MOV", visibility="hidden")
    photo = home.photo(here, "still", "IMG_1.HEIC", live_video_id=video.id)
    home.fail("GET", f"/assets/{photo.id}/original", 500, times=1)
    assert (await world.run()).failed == 1
    assert len(away.assets) == 0
    away.sync_user.quota = 8
    assert (await world.run()).failed == 1
    assert [asset.visibility for asset in away.assets.values()] == ["hidden"]
    away.sync_user.quota = None
    assert (await world.run()).status == "success"
    assert len(away.assets) == 2


async def test_motion_photo_is_extracted_by_the_target():
    world = World("both", "both")
    (home, away), (here, there) = world.servers, world.albums
    home.extract_video(home.photo(here, "motion photo"))
    await world.run()
    assert away.contents(there) == ["motion photo"]
    assert away.requests.count(("POST", "/assets")) == 1
    assert len(away.assets) == 2


async def test_video_that_became_part_of_a_live_photo():
    world = World("both", "both", mirror=True)
    (home, away), (here, there) = world.servers, world.albums
    home.photo(here, "still")
    home.photo(here, "moving", "IMG_1.MOV")
    await world.run()
    [video] = [asset for asset in away.assets.values() if asset.content == b"moving"]
    video.visibility = "hidden"
    del there.assets[video.id]
    assert await world.run() is None
    assert home.contents(here) == ["moving", "still"]


async def test_hidden_video_in_the_album_is_not_sent():
    world = World("both", "both")
    (home, away), (here, there) = world.servers, world.albums
    home.photo(here, "moving", visibility="hidden")
    home.photo(here, "still")
    await world.run()
    assert away.contents(there) == ["still"]
    assert len(away.assets) == 1


async def test_unreadable_album_is_skipped():
    world = World("both", "both", "both", mirror=True)
    (home, _, third), (here, _, elsewhere) = world.servers, world.albums
    home.photo(here, "x")
    third.photo(elsewhere, "y")
    await world.run()

    del elsewhere.roles[third.sync_user.id]
    home.photo(here, "z")
    run = await world.run()

    assert (run.status, run.added, run.removed) == ("partial", 1, 0)
    assert "no longer shared with the sync user" in run.error
    assert [member.error for member in world.sync().members] == [None, None, run.error]
    assert world.contents() == [["x", "y", "z"], ["x", "y", "z"], ["x", "y"]]
    elsewhere.roles[third.sync_user.id] = "editor"
    assert (await world.run()).status == "success"
    assert world.contents() == [["x", "y", "z"]] * 3
    assert [member.error for member in world.sync().members] == [None] * 3


async def test_broken_servers_fail_the_run():
    world = World("both", "both")
    (home, away), (here, _) = world.servers, world.albums
    home.photo(here, "x")
    away.down = True
    for _ in range(3):
        run = await world.run()
        assert (run.status, run.error) == ("failed", "away did not answer")
    assert len(world.runs()) == 1
    assert world.sync().members[1].server.error == "away did not answer"
    away.down = False
    away.key = "changed"
    assert (await world.run()).error == "away rejected the API key"
    assert len(world.runs()) == 2
    away.key = "key-of-away"
    assert (await world.run()).added == 1
    assert world.sync().members[1].server.error is None


async def test_failed_second_look_removes_nothing():
    world = World("both", "both", mirror=True)
    (home, _), (here, _) = world.servers, world.albums
    home.photo(here, "x")
    home.photo(here, "y")
    await world.run()
    home.take_out(here, "x")
    original = home._search

    def search(body: dict):
        if "id" in body:
            raise httpx.ReadError("Connection reset")
        return original(body)

    home._search = search
    assert (await world.run()).error == "The connection to home was interrupted"
    assert world.contents() == [["y"], ["x", "y"]]
    home._search = original
    assert (await world.run()).removed == 1


async def test_viewer_access():
    world = World("both", "both")
    world.albums[1].roles[world.servers[1].sync_user.id] = "viewer"
    assert (await world.run()).error == "The album is only shared as Viewer on away, please change that to Editor"
    with new_session.begin() as db:
        db.execute(update(Member).where(Member.id == 2).values(mode="send"))
    world.servers[1].photo(world.albums[1], "x")
    assert (await world.run()).added == 1


@pytest.mark.parametrize(
    ("method", "path", "status", "message"),
    [
        ("GET", "/original", 500, "home refused the request: error 500"),
        ("GET", "/original", 404, "The original file is not available on home"),
        ("GET", "/original", None, "The connection to home was interrupted"),
        ("POST", "/assets", 413, "The file is too large for the proxy in front of away"),
        ("PUT", "/assets", None, "The connection to away was interrupted"),
    ],
)
async def test_failed_photos_are_tried_again(method, path, status, message):
    world = World("both", "both")
    (home, away), (here, _) = world.servers, world.albums
    for number in range(4):
        home.photo(here, f"photo {number}")
    server = home if method == "GET" else away
    server.faults = []
    server.fail(method, path, status, times=100)
    original = server._answer

    async def answer(request):
        if request.url.path.endswith("bulk-upload-check"):
            faults, server.faults = server.faults, []
            try:
                return await original(request)
            finally:
                server.faults = faults
        return await original(request)

    server._answer = answer
    run = await world.run()
    assert (run.status, run.added, run.failed) == ("partial", 0, 4)
    assert {issue.message for issue in run.issues} == {message}
    assert sorted(issue.filename for issue in run.issues) == [f"photo {number}.jpg" for number in range(4)]
    assert (await world.run()).id == run.id
    server.faults = []
    assert (await world.run()).added == 4
    assert world.contents()[0] == world.contents()[1]


async def test_damaged_file_is_not_passed_on():
    world = World("both", "both")
    (home, away), (here, _) = world.servers, world.albums
    home.photo(here, "good")
    home.photo(here, "bad").content = b"damaged"
    run = await world.run()
    assert (run.added, run.failed) == (1, 1)
    assert "does not match its checksum" in run.issues[0].message
    assert [asset.content for asset in away.assets.values()] == [b"good"]


async def test_other_source_helps_out():
    world = World("both", "both", "both")
    (home, away, _), (here, there, _) = world.servers, world.albums
    photo = home.photo(here, "x")
    away.photo(there, "x")
    home.fail("GET", f"/assets/{photo.id}/original", 500)
    run = await world.run()
    assert (run.status, run.added) == ("success", 1)
    assert world.contents() == [["x"]] * 3


async def test_full_quota_stops_uploads_but_not_downloads():
    world = World("both", "both")
    (home, away), (here, there) = world.servers, world.albums
    for number in range(30):
        home.photo(here, f"photo {number}")
        away.photo(there, f"other {number}")
    away.sync_user.quota = 0
    run = await world.run()
    assert (run.status, run.added, run.failed) == ("partial", 30, 1)
    assert run.issues[0].message == "The storage quota of the sync user on away is full"
    assert world.sync().members[1].error == run.issues[0].message
    assert away.requests.count(("POST", "/assets")) <= 3


async def test_photo_removed_during_the_run_is_no_problem():
    world = World("both", "both")
    (home, _), (here, _) = world.servers, world.albums
    home.photo(here, "x")
    home.delay = 0.05
    task = await world.start()
    while not any(path.endswith("bulk-upload-check") for _, path in world.servers[1].requests):
        await asyncio.sleep(0)
    home.take_out(here, "x")
    await asyncio.wait([task])
    assert world.runs() == []


async def test_cancel_during_a_download():
    world = World("both", "both")
    (home, away), (here, there) = world.servers, world.albums
    for number in range(20):
        home.photo(here, f"photo {number}")
    home.delay = 0.02
    await world.start()
    while sum(method == "POST" and path == "/assets" for method, path in away.requests) < 5:
        await asyncio.sleep(0.001)
    assert world.manager.progress(1).phase == "copying"
    home.delay = 60
    await asyncio.sleep(0.05)
    before = asyncio.get_running_loop().time()
    await world.manager.cancel(1)

    assert asyncio.get_running_loop().time() - before < 0.5
    assert world.manager.progress(1) is None
    [run] = world.runs()
    assert run.status == "cancelled" and run.finished_at
    assert run.added == len(there.assets) == len(away.assets) >= 5
    assert world.sync().next_run_at > now()
    assert list((config.DATA_DIR / "tmp").iterdir()) == []
    with new_session() as db:
        remembered = db.scalars(select(Copy.asset_id).where(Copy.member_id == 2)).all()
    assert set(remembered) == set(there.assets)

    home.delay = 0
    assert (await world.run()).added == 20 - run.added
    assert world.contents()[0] == world.contents()[1]
    assert len(away.assets) == 20


async def test_shutdown_continues_after_restart():
    world = World("both", "both")
    (home, _), (here, _) = world.servers, world.albums
    home.photo(here, "x")
    home.delay = 60
    await world.manager.start()
    await asyncio.sleep(0.1)
    assert world.runs()[0].status == "running"
    await world.manager.stop()
    assert world.runs() == []

    with new_session.begin() as db:
        db.add(Run(sync_id=1, status="running"))
    home.delay = 0
    world.manager = SyncManager(world.bus, transport(*world.servers))
    await world.manager.start()
    while len(world.contents()[1]) < 1 or world.manager.progress(1):
        await asyncio.sleep(0.01)
    assert [run.status for run in world.runs()] == ["success", "cancelled"]
    await world.manager.stop()


async def test_schedule(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(manager_module, "POLL_SECONDS", 0.01)
    world = World("both", "both")
    checks = world.servers[0].requests

    async def count_runs() -> int:
        checks.clear()
        await asyncio.sleep(0.15)
        return checks.count(("GET", "/server/version"))

    world.change(next_run_at=now() + timedelta(minutes=1))
    await world.manager.start()
    assert await count_runs() == 0
    world.change(next_run_at=now() - timedelta(minutes=1))
    assert await count_runs() == 1
    world.change(next_run_at=now() - timedelta(minutes=1), enabled=False)
    assert await count_runs() == 0
    world.manager.run_now(1)
    world.manager.run_now(1)
    assert await count_runs() == 1
    assert world.sync().next_run_at is None
    await world.manager.stop()


async def test_history_is_short():
    world = World("both", "both")
    (home, _), (here, _) = world.servers, world.albums
    with new_session.begin() as db:
        db.add_all(Run(sync_id=1, status="success", added=1) for _ in range(60))
    home.photo(here, "x")
    await world.run()
    assert len(world.runs()) == 50


async def test_three_photos_at_a_time_and_calm_events():
    world = World("both", "both")
    (home, _), (here, _) = world.servers, world.albums
    for number in range(30):
        home.photo(here, f"photo {number}")
    active = most = 0
    original = home._answer

    async def answer(request):
        nonlocal active, most
        if not request.url.path.endswith("/original"):
            return await original(request)
        active += 1
        most = max(most, active)
        await asyncio.sleep(0.01)
        active -= 1
        return await original(request)

    home._answer = answer
    events = []
    publish = world.bus.publish
    world.bus.publish = lambda sync_id: (events.append(world.manager.progress(sync_id)), publish(sync_id))
    assert (await world.run()).added == 30
    assert most == 3
    assert events[-1] is None
    assert len(events) < 20


@pytest.mark.parametrize("broken", [False, True])
async def test_progress_counts_every_photo(broken: bool):
    world = World("both", "both", "receive")
    (home, away, third), (here, _, _) = world.servers, world.albums
    for number in range(10):
        home.photo(here, f"photo {number}")
        if number < 3:
            away.photo(None, f"photo {number}", owner=away.sync_user)
    third.photo(None, "photo 0", owner=third.sync_user, trashed=True)
    if broken:
        home.fail("GET", "/original", 500, times=2)
        third.sync_user.quota = 0
    steps = []
    task = await world.start()
    engine = world.manager._runners[1]
    report = engine._report

    def watch(**changes):
        report(**changes)
        if engine.progress.phase == "copying":
            steps.append((engine.progress.done, engine.progress.total))

    engine._report = watch
    await asyncio.wait([task])
    assert sorted(set(steps)) == [(done, 10) for done in range(11)]
    assert steps == sorted(steps)
    [run] = world.runs()
    assert run.added == sum(len(album.assets) for album in world.albums) - 10
    assert run.added < 19 if broken else run.added == 19


async def test_empty_album_gets_a_cover():
    world = World("both", "both")
    (home, _), (here, there) = world.servers, world.albums
    first = home.photo(here, "x")
    await world.run()
    covers = [member.cover_asset_id for member in world.sync().members]
    assert covers == [first.id, *there.assets]


async def test_preview():
    world = World("both", "both", "receive")
    (home, away, _), (here, there, elsewhere) = world.servers, world.albums
    home.photo(here, "x")
    home.photo(here, "shared")
    away.photo(there, "shared")
    away.photo(there, "y", external=True)
    members = [
        MemberIn(server_id=number, album_id=album.id, mode=mode)
        for number, (album, mode) in enumerate(zip(world.albums, ("both", "both", "receive"), strict=True), 1)
    ]
    preview = await world.manager.preview(members)
    assert [(member.asset_count, member.will_receive) for member in preview.members] == [(2, 1), (2, 1), (0, 3)]
    assert world.writes(0) == world.writes(1) == world.writes(2) == 0
    elsewhere.roles.clear()
    with pytest.raises(ImmichError, match="does not exist on third anymore"):
        await world.manager.preview(members)


async def test_same_server_twice():
    world = World("both", "both")
    (home, _), (here, _) = world.servers, world.albums
    second: FakeAlbum = home.album("Second")
    with new_session.begin() as db:
        db.execute(update(Member).where(Member.id == 2).values(server_id=1, album_id=second.id))
    home.photo(here, "x")
    home.photo(second, "y")
    assert (await world.run()).added == 2
    assert home.contents(here) == home.contents(second) == ["x", "y"]
    assert await world.run() is None


async def test_keys_stay_secret(caplog: pytest.LogCaptureFixture):
    caplog.set_level(logging.INFO)
    world = World("both", "both")
    (home, away), (here, _) = world.servers, world.albums
    home.photo(here, "x")
    await world.run()
    away.fail("GET", "/albums", 500, "boom")
    await world.run()
    home.key = away.key = "other"
    await world.run()
    texts = caplog.text + str([(run.error, [issue.message for issue in run.issues]) for run in world.runs()])
    assert "key-of" not in texts and "added 1, removed 0, failed 0" in texts


async def test_unexpected_answers_do_not_break_the_service(caplog: pytest.LogCaptureFixture):
    world = World("both", "both")
    world.servers[0]._asset = lambda asset: {"id": asset.id}
    world.servers[0].photo(world.albums[0], "x")
    assert "Something unexpected went wrong" in (await world.run()).error
    assert "KeyError" in caplog.text
