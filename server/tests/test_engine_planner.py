import random

import pytest

from immich_multi_sync.engine.planner import AlbumState, Seen, plan

A, B, C = 1, 2, 3


def album(mode: str, now: str | None, had: str = "", once: str = "", due: str = "") -> AlbumState:
    memory = {f"{c}-old": Seen(c) for c in had} | {f"{c}-old": Seen(c, False) for c in once}
    memory |= {f"{c}-old": Seen(c, True, True) for c in due}
    known = had + once + due
    assets = None if now is None else {f"{c}-old" if c in known else f"{c}-new": c for c in now}
    return AlbumState(mode, assets, memory)


@pytest.mark.parametrize(
    ("albums", "mirror", "copies", "removals"),
    [
        # First run
        ({A: album("both", "xy"), B: album("both", "yz")}, False, {"x": [B], "z": [A]}, {}),
        ({A: album("send", "x"), B: album("receive", "z")}, False, {"x": [B]}, {}),
        ({A: album("both", "x"), B: album("receive", "z"), C: album("send", "")}, True, {"x": [B]}, {}),
        # Removed by hand in B
        ({A: album("both", "x", had="x"), B: album("both", "", had="x")}, False, {}, {}),
        ({A: album("both", "x", had="x"), B: album("both", "", once="x")}, False, {}, {}),
        ({A: album("both", "x", had="x"), B: album("both", "", had="x")}, True, {}, {A: ["x-old"]}),
        ({A: album("send", "x", had="x"), B: album("both", "", had="x")}, True, {}, {}),
        ({A: album("both", "x", had="x"), B: album("receive", "", had="x")}, True, {}, {}),
        # Added again in A
        ({A: album("both", "x", once="x"), B: album("both", "", once="x")}, True, {"x": [B]}, {}),
        ({A: album("both", "x"), B: album("both", "", had="x")}, True, {"x": [B]}, {}),
        # New album
        (
            {A: album("both", "x", had="x"), B: album("both", "", had="x"), C: album("both", "")},
            True,
            {},
            {A: ["x-old"]},
        ),
        ({A: album("send", "x", had="x"), B: album("both", "", had="x"), C: album("both", "")}, True, {"x": [C]}, {}),
        # A removal that did not work the last time
        ({A: album("both", "", once="x"), B: album("both", "x", due="x")}, True, {}, {B: ["x-old"]}),
        ({A: album("both", "", once="x"), B: album("both", "x", due="x")}, False, {"x": []}, {}),
        ({A: album("both", "x", once="x"), B: album("both", "x", due="x")}, True, {}, {}),
        ({A: album("both", "x", had="x"), B: album("both", "", due="x")}, True, {}, {}),
        # Unreadable
        (
            {A: album("both", None, had="x"), B: album("both", "xy", had="x"), C: album("both", "x")},
            True,
            {"y": [C]},
            {},
        ),
    ],
)
def test_plan(albums, mirror, copies, removals):
    result = plan(albums, mirror)
    assert result.copies == {checksum: keys for checksum, keys in copies.items() if keys}
    assert result.removals == removals


def test_failed_copy_stays_due():
    albums = {A: album("both", "x", once="x"), B: album("both", "", once="x")}
    memory = plan(albums, False).memory
    assert memory == {A: {"x-old": Seen("x")}, B: {}}
    again = {A: AlbumState("both", {"x-old": "x"}, memory[A]), B: AlbumState("both", {}, memory[B])}
    assert plan(again, False).copies == {"x": [B]}


def test_unreadable_album_catches_up():
    albums = {A: album("both", "y", had="x", once="y"), B: album("both", None, had="x", once="y")}
    result = plan(albums, True)
    assert result.copies == result.removals == {}
    assert result.memory[B] == {"x-old": Seen("x", True, True)}
    back = {
        A: AlbumState("both", {"y-old": "y"}, result.memory[A]),
        B: AlbumState("both", {"x-old": "x"}, result.memory[B]),
    }
    result = plan(back, True)
    assert result.copies == {"y": [B]}
    assert result.removals == {B: ["x-old"]}


def test_photo_added_after_a_removal_stays():
    # B still waits for the removal, C had it and then got its own x again
    albums = {A: album("both", "", once="x"), B: album("both", "", due="x"), C: album("receive", "x", once="x")}
    assert plan(albums, True).removals == {}


def test_unknown_photo_in_unreadable_album_stays():
    result = plan({A: album("both", "", had="x"), B: album("both", "x", had="x"), C: album("receive", None)}, True)
    assert result.removals == {B: ["x-old"]}
    back = {A: AlbumState("both", {}, result.memory[A]), B: AlbumState("both", {}, result.memory[B])}
    assert plan(back | {C: album("receive", "x")}, True).removals == {}


def test_two_copies_of_a_photo():
    twice = AlbumState("both", {"1": "x", "2": "x"}, {"1": Seen("x"), "2": Seen("x")})
    one_left = AlbumState("both", {"1": "x"}, {"1": Seen("x"), "2": Seen("x")})
    gone = AlbumState("both", {}, {"3": Seen("x")})
    assert plan({A: one_left, B: twice}, True).removals == {}
    assert plan({A: gone, B: twice}, True).removals == {B: ["1", "2"]}


@pytest.mark.parametrize("seed", range(300))
def test_random_plans_settle(seed: int):
    pick = random.Random(seed)
    mirror = pick.random() < 0.5
    keys = range(pick.randint(2, 5))
    modes = {key: pick.choice(["both", "send", "receive"]) for key in keys}
    albums: dict[int, dict[str, str]] = {key: {} for key in keys}
    memory: dict[int, dict[str, Seen]] = {key: {} for key in keys}
    count = 0

    def run(reliability: float) -> bool:
        states = {
            key: AlbumState(modes[key], dict(albums[key]) if pick.random() < reliability else None, memory[key])
            for key in keys
        }
        result = plan(states, mirror)
        memory.update(result.memory)
        for key, ids in result.removals.items():
            assert modes[key] != "send"
            for asset_id in ids:
                if pick.random() < reliability:
                    memory[key][asset_id] = Seen(albums[key].pop(asset_id), False)
        for checksum, targets in result.copies.items():
            assert any(checksum in albums[key].values() for key in keys if modes[key] != "receive")
            for key in targets:
                assert modes[key] != "send"
                assert checksum not in albums[key].values()
                if pick.random() < reliability:
                    albums[key][f"{checksum} in {key}"] = checksum
                    memory[key][f"{checksum} in {key}"] = Seen(checksum)
        return bool(result.copies or result.removals)

    for _ in range(40):
        key = pick.choice(keys)
        if pick.random() < 0.5:
            count += 1
            albums[key][f"asset {count}"] = pick.choice("abcdef")
        elif albums[key]:
            del albums[key][pick.choice(list(albums[key]))]
        if pick.random() < 0.5:
            run(0.7)
    run(1)
    assert not run(1)
    for key in keys:
        missing = {c for other in keys if modes[other] != "receive" for c in albums[other].values()}
        missing -= set(albums[key].values())
        if modes[key] != "send":
            assert missing <= {seen.checksum for seen in memory[key].values()}
