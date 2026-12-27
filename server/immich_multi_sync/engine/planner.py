from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import NamedTuple


class Seen(NamedTuple):
    checksum: str
    in_album: bool = True
    removal_due: bool = False


@dataclass
class AlbumState:
    mode: str
    assets: dict[str, str] | None  # asset id -> checksum, None if unreadable
    memory: dict[str, Seen] = field(default_factory=dict)

    @property
    def sends(self) -> bool:
        return self.mode != "receive"

    @property
    def receives(self) -> bool:
        return self.mode != "send"


@dataclass
class Plan:
    copies: dict[str, list[int]]  # checksum -> albums that get it
    removals: dict[int, list[str]]  # album -> asset ids
    memory: dict[int, dict[str, Seen]]


def plan(albums: dict[int, AlbumState], mirror_removals: bool) -> Plan:
    now = {key: set((album.assets or {}).values()) for key, album in albums.items()}
    had = {key: {seen.checksum for seen in album.memory.values() if seen.in_album} for key, album in albums.items()}
    ever = {key: {seen.checksum for seen in album.memory.values()} for key, album in albums.items()}
    due = {key: {seen.checksum for seen in album.memory.values() if seen.removal_due} for key, album in albums.items()}

    senders = [key for key, album in albums.items() if album.sends and album.assets is not None]
    receivers = [key for key, album in albums.items() if album.receives]

    appeared = _union(now[key] - had[key] for key in senders)
    leaving: dict[int, set[str]] = {key: set() for key in albums}
    if mirror_removals:
        # Own removals do not count
        disappeared = _union(had[key] - now[key] - due[key] for key in senders)
        for key in receivers:
            leaving[key] = (disappeared & (now[key] | had[key]) | due[key]) - appeared

    available = _union(now[key] - leaving[key] for key in senders)
    copies: dict[str, list[int]] = {}
    memory = {}
    for key, album in albums.items():
        readable = album.assets is not None
        wanted = available - now[key] - (ever[key] - appeared) if album.receives else set()
        if readable:
            for checksum in wanted:
                copies.setdefault(checksum, []).append(key)
        memory[key] = _remember(album, wanted, leaving[key])

    removals = {}
    for key in receivers:
        if ids := [asset_id for asset_id, checksum in (albums[key].assets or {}).items() if checksum in leaving[key]]:
            removals[key] = ids
    return Plan(copies, removals, memory)


def _remember(album: AlbumState, wanted: set[str], leaving: set[str]) -> dict[str, Seen]:
    memory = {}
    for asset_id, seen in album.memory.items():
        in_album = seen.in_album and album.assets is None
        # Forgotten until it arrives, so a failed copy is tried again
        if in_album or seen.checksum not in wanted:
            memory[asset_id] = Seen(seen.checksum, in_album, in_album and seen.checksum in leaving)
    for asset_id, checksum in (album.assets or {}).items():
        memory[asset_id] = Seen(checksum, True, checksum in leaving)
    return memory


def _union(sets: Iterable[set[str]]) -> set[str]:
    return set().union(*sets)
