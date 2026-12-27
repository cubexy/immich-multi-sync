import os
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from immich_admin import Account, sha1, wait_until
from service import Service

TAKEN = datetime(2026, 5, 1, 12, tzinfo=UTC)


@dataclass
class Side:
    """An Immich server with the owner of the albums and the account our service uses."""

    admin: Account
    owner: Account
    sync: Account
    server_id: int
    key_id: str

    def album(self, name: str, *asset_ids: str, role: str = "editor") -> "Album":
        return Album(self, self.owner.new_album(name, list(asset_ids), self.sync, role))


@dataclass
class Album:
    side: Side
    id: str
    checksums: dict[str, str] = field(default_factory=dict)

    def put(self, name: str, content: bytes, taken: datetime = TAKEN, live_video_id: str | None = None) -> str:
        asset_id = self.side.owner.upload(name, content, taken, live_video_id)
        self.side.owner.add(self.id, asset_id)
        return asset_id

    def member(self, mode: str = "both") -> dict:
        return {"server_id": self.side.server_id, "album_id": self.id, "mode": mode}

    def assets(self) -> dict[str, dict]:
        """By file name. Fails when a name shows up twice."""
        assets = self.side.owner.album(self.id)
        by_name = {asset["originalFileName"]: asset for asset in assets}
        assert len(by_name) == len(assets), sorted(asset["originalFileName"] for asset in assets)
        return by_name

    def names(self) -> set[str]:
        return set(self.assets())

    def content(self) -> set[tuple]:
        """What has to be the same on every server."""
        return {
            (name, self.checksum(asset), asset["type"], asset["fileCreatedAt"], asset["localDateTime"])
            for name, asset in self.assets().items()
        }

    def checksum(self, asset: dict) -> str:
        # external libraries report the SHA-1 of the path
        if not asset["libraryId"]:
            return asset["checksum"]
        if asset["id"] not in self.checksums:
            self.checksums[asset["id"]] = sha1(self.side.owner.original(asset["id"]))
        return self.checksums[asset["id"]]


def assert_same(*albums: Album) -> None:
    def difference():
        contents = [album.content() for album in albums]
        return set.union(*contents) - set.intersection(*contents)

    # Immich reads the dates from the file after the upload
    try:
        wait_until(lambda: not difference(), 20)
    except AssertionError:
        raise AssertionError(f"the albums differ: {difference()}") from None


@pytest.fixture(scope="session")
def service(tmp_path_factory):
    service = Service(tmp_path_factory.mktemp("data"))
    service.start()
    service.set_up()
    yield service
    service.stop()


@pytest.fixture(scope="session")
def new_side(service):
    created = []

    def create(letter: str) -> Side:
        admin = Account(os.environ[f"IMMICH_{letter}_URL"], os.environ[f"IMMICH_{letter}_ADMIN_KEY"])
        tag = uuid4().hex[:8]
        owner = admin.new_user("Owner", f"owner-{tag}@example.com")
        sync = admin.new_user("Sync", f"sync-{tag}@example.com")
        created.append((admin, owner, sync))
        key_id, key = sync.new_key()
        return Side(admin, owner, sync, service.add_server(f"{letter} {tag}", admin.url, key), key_id)

    yield create
    for admin, owner, sync in created:
        admin.delete_user(owner)
        admin.delete_user(sync)


@pytest.fixture(scope="session")
def a(new_side) -> Side:
    return new_side("A")


@pytest.fixture(scope="session")
def b(new_side) -> Side:
    return new_side("B")


@pytest.fixture
def new_sync(service):
    created = []

    def create(*members: dict, wait: bool = True, **options) -> int:
        body = {"name": "End to end", "interval_minutes": 10080, "members": members, **options}
        sync_id = service.call("POST", "syncs", body)["id"]
        created.append(sync_id)
        if wait:
            state = service.finished(sync_id)
            if (run := state["last_run"]) and run["status"] != "success":
                raise AssertionError(f"{run} {service.issues(sync_id)}")
        return sync_id

    yield create
    for sync_id in created:
        service.call("DELETE", f"syncs/{sync_id}")
