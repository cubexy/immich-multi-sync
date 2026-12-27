import asyncio
import random
import re
from datetime import timedelta

import pytest
from sqlalchemy import select

from immich_multi_sync.db import new_session
from immich_multi_sync.engine import runner
from immich_multi_sync.models import Copy
from tests.fake_immich import TAKEN, FakeImmich
from tests.test_engine_sync import World

pytestmark = pytest.mark.usefixtures("database", "no_waiting")

HARMLESS = re.compile(
    r"GET .*|POST /search/metadata|POST /assets/bulk-upload-check|POST /assets|(PUT|DELETE) /albums/[^/]+/assets"
)
FAULTS = [
    ("GET", "/original", 500),
    ("GET", "/original", None),
    ("GET", "/albums/", 502),
    ("POST", "/search/metadata", None),
    ("POST", "/assets", 413),
    ("POST", "/bulk-upload-check", 504),
    ("PUT", "/assets", 500),
    ("DELETE", "/assets", None),
]


class Household:
    """People who add and remove photos while the syncs run, fail and get cancelled."""

    def __init__(self, seed: int):
        self.pick = random.Random(seed)
        self.mirror = self.pick.random() < 0.5
        self.modes = ["both", "both"]
        while not any(mode != "receive" for mode in self.modes) or self.modes == ["both", "both"]:
            self.modes = self.pick.choices(["both", "both", "send", "receive"], k=self.pick.randint(2, 4))
            if self.pick.random() < 0.3 or "both" in self.modes:
                break
        if all(mode == "send" for mode in self.modes) or all(mode == "receive" for mode in self.modes):
            self.modes[0] = "both"
        self.world = World(*self.modes, mirror=self.mirror)
        self.banned: set[tuple[int, str]] = set()
        self.gone: set[tuple[int, str]] = set()
        for server in self.world.servers:
            server.random_ties = True

    def senders(self) -> list[int]:
        return [number for number, mode in enumerate(self.modes) if mode != "receive"]

    def remembered(self, number: int) -> dict[str, Copy]:
        with new_session() as db:
            return {row.asset_id: row for row in db.scalars(select(Copy).where(Copy.member_id == number + 1))}

    def seen(self, number: int, content: str) -> list[Copy]:
        """What the sync remembers of the copies that are in the album right now."""
        server, album = self.world.servers[number], self.world.albums[number]
        ids = {id for id in album.assets if server.assets[id].content == content.encode()}
        return [row for id, row in self.remembered(number).items() if id in ids and row.in_album]

    def is_news(self, content: str) -> bool:
        """A sending album has the photo and the sync does not know yet."""
        for number in self.senders():
            if content in self.world.contents()[number] and not self.seen(number, content):
                return True
        return False

    def add(self) -> None:
        number = self.pick.randrange(len(self.modes))
        server, content = self.world.servers[number], self.pick.choice("abcdefgh")
        for expected in self.banned, self.gone:
            changed = range(len(self.modes)) if number in self.senders() else [number]
            expected.difference_update((album, content) for album in changed)
        created = TAKEN + timedelta(days=self.pick.randrange(8))
        server.photo(self.world.albums[number], content, external=self.pick.random() < 0.15, created=created)

    def remove(self) -> None:
        number = self.pick.randrange(len(self.modes))
        server, album = self.world.servers[number], self.world.albums[number]
        if not album.assets:
            return
        content = server.assets[self.pick.choice(list(album.assets))].content.decode()
        seen = self.seen(number, content)
        server.take_out(album, content)
        if seen and not self.is_news(content):
            self.banned.add((number, content))
            # A removal that was already on its way is old news, photos added after it stay
            if self.mirror and number in self.senders() and not all(row.removal_due for row in seen):
                for other, mode in enumerate(self.modes):
                    unknown = content in self.world.contents()[other] and not self.seen(other, content)
                    if mode != "send" and not unknown:
                        self.gone.add((other, content))

    def disturb(self) -> None:
        server: FakeImmich = self.pick.choice(self.world.servers)
        if self.pick.random() < 0.3:
            server.down = True
        else:
            server.fail(*self.pick.choice(FAULTS), times=self.pick.randint(1, 6))

    def repair(self) -> None:
        for server in self.world.servers:
            server.down, server.faults = False, []

    async def run(self, cancel: bool = False) -> None:
        task = await self.world.start()
        if cancel:
            await asyncio.sleep(self.pick.uniform(0, 0.03))
            await self.world.manager.cancel(1)
        else:
            await asyncio.wait([task])
        assert not self.world.manager._tasks
        assert all(run.status != "running" and "unexpected" not in (run.error or "") for run in self.world.runs())

    def check(self) -> None:
        contents = self.world.contents()
        for number, content in self.banned:
            assert content not in contents[number], "put back after a removal by hand"
        for server, album, mode in zip(self.world.servers, self.world.albums, self.modes, strict=True):
            requests = [f"{method} {path}" for method, path in server.requests]
            assert all(HARMLESS.fullmatch(request) for request in requests)
            if mode == "send":
                assert not any(request.startswith(("PUT", "DELETE")) for request in requests)
            own = [asset.checksum for asset in server.assets.values() if asset.owner is server.sync_user]
            assert len(own) == len(set(own))
            assert not any(asset.trashed for asset in server.assets.values())
            assert album.id


@pytest.mark.parametrize("seed", range(80))
async def test_everything_settles(seed: int, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("immich_multi_sync.immich.PAGE_SIZE", 5)
    monkeypatch.setattr(runner, "BATCH_SIZE", 3)
    house = Household(seed)
    for _ in range(12):
        for _ in range(house.pick.randint(0, 5)):
            house.pick.choice([house.add, house.add, house.remove])()
        if house.pick.random() < 0.4:
            house.disturb()
        await house.run(cancel=house.pick.random() < 0.3)
        house.check()
        house.repair()

    for server in house.world.servers:
        server.random_ties = False
    await house.run()
    house.check()
    settled = house.world.contents()
    changes = [house.world.writes(number) for number in range(len(house.modes))]
    await house.run()
    assert house.world.contents() == settled
    assert [house.world.writes(number) for number in range(len(house.modes))] == changes

    sent = {content for number in house.senders() for content in settled[number]}
    sent_for_good = {c for number, mode in enumerate(house.modes) if mode == "send" for c in settled[number]}
    for number, mode in enumerate(house.modes):
        if mode == "send":
            continue
        gone = {content for album, content in house.gone if album == number}
        assert not (gone - sent_for_good) & set(settled[number]), "a removal was not passed on"
        past = [asset_id for asset_id, row in house.remembered(number).items() if not row.in_album]
        once = {house.world.servers[number].assets[asset_id].content.decode() for asset_id in past}
        assert sent - set(settled[number]) <= once, "a photo did not arrive"
