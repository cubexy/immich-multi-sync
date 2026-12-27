import os
import shutil
import subprocess
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import httpx
import media
import pytest
from conftest import TAKEN, assert_same
from immich_admin import sha1, wait_until

BIG = 6 * 1024 * 1024
LARGE = 400 * 1024 * 1024


def new_photo(size: int = 0) -> bytes:
    return media.photo(TAKEN, size)


DIRECTIONS = pytest.mark.parametrize("direction", ["a to b", "b to a"])


def sides(direction, a, b):
    return (a, b) if direction == "a to b" else (b, a)


def assert_nothing_to_do(service, sync_id, *albums):
    before = [album.assets().keys() for album in albums]
    libraries = [len(album.side.sync.library()) for album in albums]
    runs = service.runs(sync_id)
    state = service.run(sync_id)
    assert service.runs(sync_id) == runs
    assert not any(member["error"] for member in state["members"])
    assert [album.assets().keys() for album in albums] == before
    assert [len(album.side.sync.library()) for album in albums] == libraries


def test_scheduled_run(service, new_sync, a, b):
    left, right = a.album("Schedule"), b.album("Schedule")
    left.put("first.jpg", new_photo())
    new_sync(left.member(), right.member(), interval_minutes=1)
    left.put("second.jpg", new_photo())
    wait_until(lambda: "second.jpg" in right.names(), 80)


def test_first_sync_in_both_directions(service, new_sync, a, b):
    left, right = a.album("Both ways"), b.album("Both ways")
    for number in range(6):
        left.put(f"same time {number}.jpg", new_photo())
    left.put("screen.png", media.png())
    left.put("Grüße aus Köln (1).jpg", new_photo())
    right.put("clip.mp4", media.video())
    right.put("from b.jpg", media.photo(TAKEN.replace(year=2019)), TAKEN.replace(year=2019))
    members = [left.member(), right.member()]
    preview = service.call("POST", "syncs/preview", {"members": members})["members"]
    assert [(member["asset_count"], member["will_receive"]) for member in preview] == [(8, 2), (2, 8)]

    sync_id = new_sync(*members)
    assert service.runs(sync_id)[0]["added"] == 10
    assert len(left.names()) == 10
    assert_same(left, right)
    assert_nothing_to_do(service, sync_id, left, right)

    left.put("new on a.jpg", new_photo())
    right.put("new on b.jpg", new_photo())
    assert service.run(sync_id)["last_run"]["added"] == 2
    assert len(right.names()) == 12
    assert_same(left, right)
    assert_nothing_to_do(service, sync_id, left, right)


@DIRECTIONS
def test_live_and_motion_photos(service, new_sync, a, b, direction):
    source, target = sides(direction, a, b)
    left, right = source.album("Live"), target.album("Live")
    clip = media.video(".mov")
    clip_id = source.owner.upload("IMG_1.mov", clip, TAKEN)
    left.put("IMG_1.jpg", new_photo(), live_video_id=clip_id)
    left.put("PXL_2.MP.jpg", media.motion_photo(TAKEN))
    wait_until(lambda: left.assets()["PXL_2.MP.jpg"]["livePhotoVideoId"], message="Immich found no motion video")

    sync_id = new_sync(left.member(), right.member())
    assert_same(left, right)
    live = right.assets()["IMG_1.jpg"]
    copied_clip = target.sync.asset(live["livePhotoVideoId"])
    assert copied_clip["checksum"] == sha1(clip)
    assert copied_clip["visibility"] == "hidden"
    motion = wait_until(lambda: right.assets()["PXL_2.MP.jpg"]["livePhotoVideoId"], message="no motion video")
    assert "/encoded-video/" in target.sync.asset(motion)["originalPath"]
    assert not {live["livePhotoVideoId"], motion} & target.sync.timeline()
    assert_nothing_to_do(service, sync_id, left, right)


@pytest.mark.skipif("IMMICH_A_EXTERNAL_DIR" not in os.environ, reason="no external library folder")
def test_external_library(service, new_sync, a, b):
    folder = uuid4().hex
    path = Path(os.environ["IMMICH_A_EXTERNAL_DIR"], folder)
    path.mkdir(parents=True)
    only_outside, on_both = new_photo(), new_photo()
    (path / "outside.jpg").write_bytes(only_outside)
    (path / "on both.jpg").write_bytes(on_both)
    body = {"ownerId": a.owner.id, "importPaths": [f"{os.environ['IMMICH_A_EXTERNAL_PATH']}/{folder}"]}
    library = a.admin.call("POST", "libraries", json=body)

    def all_offline(offline: bool) -> bool:
        # The host may show a changed folder late
        a.admin.call("POST", f"libraries/{library['id']}/scan")
        time.sleep(1)
        return all(a.owner.asset(asset["id"])["isOffline"] == offline for asset in found)

    unplugged = path.with_name(f"{folder}-unplugged")
    try:
        a.admin.call("POST", f"libraries/{library['id']}/scan")
        found = wait_until(lambda: (assets := a.owner.library(libraryId=library["id"])) and len(assets) == 2 and assets)
        left, right = a.album("External", *(asset["id"] for asset in found)), b.album("External")
        right.put("on both.jpg", on_both)
        sync_id = new_sync(left.member(), right.member())
        assert left.names() == {"outside.jpg", "on both.jpg"}
        assert right.assets()["outside.jpg"]["checksum"] == sha1(only_outside)
        assert_same(left, right)
        assert_nothing_to_do(service, sync_id, left, right)

        # Like an unplugged disk
        service.call("PATCH", f"syncs/{sync_id}", {"mirror_removals": True})
        path.rename(unplugged)
        wait_until(lambda: all_offline(True), message="still online")
        service.run(sync_id)
        assert right.names() == {"outside.jpg", "on both.jpg"}
        unplugged.rename(path)
        wait_until(lambda: all_offline(False), message="still offline")
        assert_same(left, right)
        assert_nothing_to_do(service, sync_id, left, right)
    finally:
        a.admin.call("DELETE", f"libraries/{library['id']}")
        for leftover in (path, unplugged):
            shutil.rmtree(leftover, ignore_errors=True)


def test_existing_photos_are_not_duplicated(service, new_sync, a, b):
    left, right = a.album("Existing"), b.album("Existing")
    in_both_albums, in_sync_library = new_photo(), new_photo()
    left.put("in both albums.jpg", in_both_albums)
    right.put("in both albums.jpg", in_both_albums)
    left.put("in library.jpg", in_sync_library)
    existing = b.sync.upload("in library.jpg", in_sync_library, TAKEN)
    left_library, right_library = len(a.sync.library()), len(b.sync.library())

    sync_id = new_sync(left.member(), right.member())
    assert right.assets()["in library.jpg"]["id"] == existing
    assert (len(a.sync.library()), len(b.sync.library())) == (left_library, right_library)
    assert_same(left, right)
    assert_nothing_to_do(service, sync_id, left, right)


def test_photo_in_the_trash_of_the_sync_account(service, new_sync, a, b):
    left, right = a.album("Trashed copy"), b.album("Trashed copy")
    content = new_photo()
    trashed = b.sync.upload("binned.jpg", content, TAKEN)
    b.sync.trash(trashed)
    left.put("binned.jpg", content)
    left.put("fine.jpg", new_photo())
    sync_id = new_sync(left.member(), right.member(), wait=False)
    assert service.finished(sync_id)["last_run"]["status"] == "partial"
    issues = service.issues(sync_id)
    assert [issue["filename"] for issue in issues] == ["binned.jpg"]
    assert "trash" in issues[0]["message"].lower()
    assert right.names() == {"fine.jpg"}

    b.sync.restore(trashed)
    assert service.run(sync_id)["last_run"]["status"] == "success"
    assert_same(left, right)


def test_removal_without_mirroring(service, new_sync, a, b):
    left, right = a.album("Keep"), b.album("Keep")
    first = left.put("removed on a.jpg", new_photo())
    left.put("removed on b.jpg", new_photo())
    right.put("stays.jpg", new_photo())
    sync_id = new_sync(left.member(), right.member())
    left.side.owner.remove(left.id, first)
    right.side.owner.remove(right.id, right.assets()["removed on b.jpg"]["id"])
    for _ in range(2):
        service.run(sync_id)
        assert left.names() == {"removed on b.jpg", "stays.jpg"}
        assert right.names() == {"removed on a.jpg", "stays.jpg"}


@DIRECTIONS
def test_removal_with_mirroring(service, new_sync, a, b, direction):
    source, target = sides(direction, a, b)
    left, right = source.album("Mirror"), target.album("Mirror")
    own = left.put("own.jpg", new_photo())
    theirs = right.put("theirs.jpg", new_photo())
    left.put("stays.jpg", new_photo())
    sync_id = new_sync(left.member(), right.member(), mirror_removals=True)
    copy_on_a, copy_on_b = left.assets()["theirs.jpg"]["id"], right.assets()["own.jpg"]["id"]

    left.side.owner.remove(left.id, own, copy_on_a)
    state = service.run(sync_id)
    assert (state["last_run"]["status"], state["last_run"]["removed"]) == ("success", 2)
    assert left.names() == right.names() == {"stays.jpg"}
    assert not target.sync.asset(copy_on_b)["isTrashed"]
    assert not target.owner.asset(theirs)["isTrashed"]
    assert {copy_on_b} <= target.sync.timeline()
    assert {theirs} <= target.owner.timeline()
    assert_nothing_to_do(service, sync_id, left, right)

    left.side.owner.add(left.id, own)
    service.run(sync_id)
    assert right.assets()["own.jpg"]["id"] == copy_on_b


def test_mirroring_until_a_date(service, new_sync, a, b):
    left, right = a.album("Until"), b.album("Until")
    early, late = left.put("early.jpg", new_photo()), left.put("late.jpg", new_photo())
    left.put("stays.jpg", new_photo())

    def ends_in(seconds: int) -> dict:
        return {"mirror_removals": True, "mirror_until": (datetime.now(UTC) + timedelta(seconds=seconds)).isoformat()}

    # The last check comes a minute before the end
    sync_id = new_sync(left.member(), right.member(), **ends_in(65))
    a.owner.remove(left.id, early)
    wait_until(lambda: right.names() == {"late.jpg", "stays.jpg"}, 20, "the last check did not come")

    assert service.call("PATCH", f"syncs/{sync_id}", ends_in(3))["mirror_removals"]
    wait_until(lambda: not service.sync(sync_id)["mirror_removals"], 10)
    assert service.sync(sync_id)["mirror_until"] is None
    a.owner.remove(left.id, late)
    left.put("new.jpg", new_photo())
    service.run(sync_id)
    assert left.names() == {"stays.jpg", "new.jpg"}
    assert right.names() == {"late.jpg", "stays.jpg", "new.jpg"}


@DIRECTIONS
def test_linking_a_live_photo_later(service, new_sync, a, b, direction):
    source, target = sides(direction, a, b)
    left, right = source.album("Linked later"), target.album("Linked later")
    photo, clip = left.put("IMG_3.jpg", new_photo()), left.put("IMG_3.mov", media.video(".mov"))
    sync_id = new_sync(left.member(), right.member(), mirror_removals=True)
    source.owner.call("PUT", f"assets/{photo}", json={"livePhotoVideoId": clip})
    assert source.owner.asset(clip)["visibility"] == "hidden"
    for _ in range(2):
        assert not (service.run(sync_id)["last_run"] or {})["removed"]
        assert right.names() == {"IMG_3.jpg", "IMG_3.mov"}


@DIRECTIONS
def test_album_count_matches_the_listing(a, b, direction):
    source, _ = sides(direction, a, b)
    album = source.album("Count")
    ids = [album.put(f"{number}.jpg", new_photo()) for number in range(6)]
    clip = album.put("live.mov", media.video(".mov"))
    source.owner.call("PUT", "assets", json={"ids": ids[:1], "visibility": "archive"})
    source.owner.call("POST", "stacks", json={"assetIds": ids[1:3]})
    source.owner.call("PUT", f"assets/{ids[3]}", json={"livePhotoVideoId": clip})
    source.owner.trash(ids[4])
    count = source.sync.call("GET", f"albums/{album.id}")["assetCount"]
    listed = [asset["originalFileName"] for asset in source.sync.album(album.id) if asset["visibility"] != "hidden"]
    assert sorted(listed) == ["0.jpg", "1.jpg", "2.jpg", "3.jpg", "5.jpg"]
    assert count == len(listed)


@DIRECTIONS
def test_full_quota(service, new_sync, a, b, direction):
    source, target = sides(direction, a, b)
    left, right = source.album("Quota"), target.album("Quota")
    left.put("too big.jpg", new_photo(BIG))
    target.admin.call("PUT", f"admin/users/{target.sync.id}", json={"quotaSizeInBytes": 1})
    try:
        sync_id = new_sync(left.member(), right.member(), wait=False)
        assert service.finished(sync_id)["last_run"]["status"] == "partial"
        assert ["quota" in issue["message"] for issue in service.issues(sync_id)] == [True]
    finally:
        target.admin.call("PUT", f"admin/users/{target.sync.id}", json={"quotaSizeInBytes": None})
    state = service.run(sync_id)
    assert state["last_run"]["status"] == "success"
    assert not any(member["error"] for member in state["members"])
    assert_same(left, right)


def test_progress_and_cover(service, new_sync, a, b):
    left, right = a.album("Progress"), b.album("Progress")
    for number in range(20):
        left.put(f"{number}.jpg", new_photo(BIG))
    sync_id = new_sync(left.member(), right.member(), wait=False)
    seen = []
    for state in service.follow(sync_id):
        if not state["progress"]:
            break
        if state["progress"]["phase"] == "copying":
            seen.append((state["progress"]["done"], state["progress"]["bytes_done"]))
    assert seen == sorted(seen)
    assert any(0 < done < 20 for done, _ in seen), seen
    cover = state["members"][1]["cover_asset_id"]
    assert cover in {asset["id"] for asset in right.assets().values()}
    for size in ("thumbnail", "preview"):
        image = service.http.get(f"servers/{b.server_id}/assets/{cover}/thumbnail", params={"size": size})
        assert image.headers["content-type"].startswith("image/")


def test_trashed_and_restored_photo(service, new_sync, a, b):
    left, right = a.album("Trash"), b.album("Trash")
    photo = left.put("comes back.jpg", new_photo())
    left.put("stays.jpg", new_photo())
    sync_id = new_sync(left.member(), right.member(), mirror_removals=True)
    a.owner.trash(photo)
    service.run(sync_id)
    assert right.names() == {"stays.jpg"}
    a.owner.restore(photo)
    service.run(sync_id)
    assert len(right.names()) == 2
    assert_same(left, right)
    assert_nothing_to_do(service, sync_id, left, right)


def test_send_only_and_receive_only(service, new_sync, a, b):
    sender, receiver = a.album("Send"), b.album("Receive")
    first = sender.put("sent.jpg", new_photo())
    receiver.put("private.jpg", new_photo())
    sync_id = new_sync(sender.member("send"), receiver.member("receive"), mirror_removals=True)
    assert sender.names() == {"sent.jpg"}
    assert receiver.names() == {"sent.jpg", "private.jpg"}

    receiver.side.owner.remove(receiver.id, receiver.assets()["sent.jpg"]["id"])
    sender.put("later.jpg", new_photo())
    service.run(sync_id)
    assert sender.names() == {"sent.jpg", "later.jpg"}
    assert receiver.names() == {"later.jpg", "private.jpg"}

    sender.side.owner.remove(sender.id, first, sender.assets()["later.jpg"]["id"])
    service.run(sync_id)
    assert receiver.names() == {"private.jpg"}


def test_three_servers_and_a_revoked_key(service, new_sync, new_side, a, b):
    c = new_side("B")
    albums = [side.album("Three") for side in (a, b, c)]
    for letter, album in zip("abc", albums, strict=True):
        album.put(f"from {letter}.jpg", new_photo())
    sync_id = new_sync(*(album.member() for album in albums), mirror_removals=True)
    assert albums[0].names() == {"from a.jpg", "from b.jpg", "from c.jpg"}
    assert_same(*albums)
    assert_nothing_to_do(service, sync_id, *albums)

    c.sync.revoke_key(c.key_id)
    albums[0].put("while c is locked out.jpg", new_photo())
    state = service.run(sync_id)
    assert state["last_run"]["status"] == "partial"
    assert [bool(member["error"]) for member in state["members"]] == [False, False, True]
    assert len(albums[1].names()) == 4
    assert_same(*albums[:2])
    assert len(albums[2].names()) == 3

    service.call("PATCH", f"servers/{c.server_id}", {"api_key": c.sync.new_key()[1]})
    a.owner.remove(albums[0].id, albums[0].assets()["from a.jpg"]["id"])
    assert service.run(sync_id)["last_run"]["status"] == "success"
    assert albums[0].names() == {"from b.jpg", "from c.jpg", "while c is locked out.jpg"}
    assert_same(*albums)


def test_viewer_is_rejected(service, a, b):
    left, right = a.album("Fine"), b.album("Look only", role="viewer")
    listed = service.call("GET", f"servers/{b.server_id}/albums")
    assert not next(album for album in listed if album["id"] == right.id)["can_edit"]
    body = {"name": "Viewer", "members": [left.member(), right.member()]}
    response = service.http.post("syncs", json=body)
    assert response.status_code == 422
    assert "Look only" in response.json()["detail"]
    body["members"][1]["mode"] = "send"
    service.call("DELETE", f"syncs/{service.call('POST', 'syncs', body)['id']}")


def start_big_copy(service, new_sync, left, right, count):
    for number in range(count):
        left.put(f"{number}.jpg", new_photo(BIG))
    sync_id = new_sync(left.member(), right.member(), wait=False)
    for state in service.follow(sync_id):
        progress = state["progress"]
        if progress and progress["phase"] == "copying" and progress["bytes_done"] > 12 * BIG:
            assert progress["total"] == count
            return sync_id


def test_pause_and_resume(service, new_sync, a, b):
    left, right = a.album("Pause"), b.album("Pause")
    sync_id = start_big_copy(service, new_sync, left, right, 40)
    state = service.call("PATCH", f"syncs/{sync_id}", {"enabled": False})
    assert not state["enabled"]
    assert not state["progress"]
    assert state["last_run"]["status"] == "cancelled"
    copied = right.names()
    assert 1 <= len(copied) < 40
    time.sleep(2)
    assert right.names() == copied
    assert len(copied) == state["last_run"]["added"]

    before = state["last_run"]["finished_at"]
    service.call("PATCH", f"syncs/{sync_id}", {"enabled": True})
    wait_until(lambda: service.sync(sync_id)["last_run"]["finished_at"] not in (None, before))
    assert len(right.names()) == 40
    assert_same(left, right)
    assert_nothing_to_do(service, sync_id, left, right)


def test_stop_in_a_large_video(service, new_sync, a, b):
    left, right = a.album("Large video"), b.album("Large video")
    left.put("large.mp4", media.video(size=LARGE))
    sync_id = new_sync(left.member(), right.member(), wait=False)
    # Past the download, so in the middle of the upload
    next(state for state in service.follow(sync_id) if (state["progress"] or {}).get("bytes_done", 0) > LARGE * 1.2)
    service.call("POST", f"syncs/{sync_id}/stop")
    state = service.sync(sync_id)
    assert state["enabled"]
    assert state["last_run"]["status"] == "cancelled"
    assert not right.names()
    assert not list(service.data_dir.glob("tmp/*"))

    assert service.run(sync_id)["last_run"]["added"] == 1
    assert_same(left, right)
    assert_nothing_to_do(service, sync_id, left, right)


def test_crash_of_the_service(service, new_sync, a, b):
    left, right = a.album("Crash"), b.album("Crash")
    sync_id = start_big_copy(service, new_sync, left, right, 40)
    service.kill()
    assert len(right.names()) < 40
    service.start()
    wait_until(lambda: len(right.names()) == 40, 60, "the run was not picked up again")
    assert_same(left, right)
    wait_until(lambda: not service.sync(sync_id)["progress"])
    assert "cancelled" in {run["status"] for run in service.runs(sync_id)}
    assert_nothing_to_do(service, sync_id, left, right)


@pytest.mark.stops_server
@pytest.mark.skipif("IMMICH_B_CONTAINER" not in os.environ, reason="no container to stop")
def test_immich_goes_away_and_comes_back(service, new_sync, a, b):
    left, right = a.album("Away"), b.album("Away")
    sync_id = start_big_copy(service, new_sync, left, right, 40)
    container = os.environ["IMMICH_B_CONTAINER"]
    subprocess.run(["docker", "kill", container], check=True, capture_output=True)
    try:
        wait_until(lambda: not service.sync(sync_id)["progress"], 90, "the run did not end")
        state = service.call("PATCH", f"syncs/{sync_id}", {"mirror_removals": True})
        assert state["last_run"]["status"] == "partial"
        assert any("did not answer" in issue["message"] for issue in service.issues(sync_id))
        assert service.run(sync_id)["last_run"]["status"] == "failed"
        assert len(left.names()) == 40
    finally:
        subprocess.run(["docker", "start", container], check=True, capture_output=True)
    wait_until(lambda: answers(b), 90, "Immich did not start again")
    assert service.run(sync_id)["last_run"]["status"] == "success"
    assert len(left.names()) == 40
    assert_same(left, right)
    assert_nothing_to_do(service, sync_id, left, right)


def answers(side) -> bool:
    try:
        side.owner.library()
    except (AssertionError, httpx.TransportError):
        return False
    return True
