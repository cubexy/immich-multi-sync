import asyncio
import json
from datetime import datetime, timedelta

import httpx
import pytest
import uvicorn
from sqlalchemy import event

from immich_multi_sync import auth
from immich_multi_sync.db import new_session, now
from immich_multi_sync.events import EventBus
from immich_multi_sync.models import Issue, Member, Run, Sync
from immich_multi_sync.routes import events
from tests.api_helpers import AWAY, COVER, EDITOR, HOME, VIEWER


@pytest.fixture
async def servers(client):
    return [
        (await client.post("/api/servers", json={"name": name, "url": url, "api_key": "anna"})).json()["id"]
        for name, url in (("Home", HOME), ("Away", AWAY))
    ]


def members(servers, *modes, albums=(EDITOR, EDITOR)):
    return [
        {"server_id": server_id, "album_id": album_id, "mode": mode}
        for server_id, album_id, mode in zip(servers, albums, modes or ("both", "both"), strict=True)
    ]


@pytest.fixture
async def sync(api, client, servers):
    answer = await client.post("/api/syncs", json={"name": "Family", "members": members(servers)})
    assert answer.status_code == 200, answer.text
    assert api.manager.calls == [("run", 1)] and api.published == [1]
    api.manager.calls.clear()
    api.published.clear()
    return answer.json()


async def test_add(client, sync):
    assert (sync["name"], sync["enabled"], sync["interval_minutes"], sync["mirror_removals"]) == (
        "Family",
        True,
        15,
        False,
    )
    assert sync["last_run"] is None and sync["progress"] is None
    assert sync["members"][1] == {
        "id": 2,
        "server_id": 2,
        "server_name": "Away",
        "album_id": EDITOR,
        "album_name": "Album-Editor",
        "album_url": f"{AWAY}/albums/{EDITOR}",
        "cover_asset_id": COVER,
        "asset_count": 2,
        "mode": "both",
        "error": None,
    }
    assert (await client.get("/api/syncs")).json() == [sync]
    assert (await client.get("/api/syncs/1")).json() == sync


@pytest.mark.parametrize("path", ["/api/syncs", "/api/syncs/preview", "/api/syncs/1"])
@pytest.mark.parametrize(
    ("modes", "albums", "sentence"),
    [
        (("receive", "receive"), (EDITOR, "new"), "No album sends photos. At least one has to"),
        (("send", "send"), (EDITOR, "new"), "No album receives photos. At least one has to"),
        (
            ("send", "both"),
            (EDITOR, VIEWER),
            "Album-Viewer on Away is shared as Viewer, so it cannot receive photos. "
            "Change the role to Editor in Immich or let this album only send",
        ),
        (("both", "both"), (EDITOR, "gone"), "The album does not exist on Away anymore"),
    ],
)
async def test_member_validation(api, client, servers, sync, path, modes, albums, sentence):
    body = {"name": "New", "members": members(servers, *modes, albums=albums)}
    answer = await (client.patch if path.endswith("1") else client.post)(path, json=body)
    assert answer.status_code == (424 if "gone" in albums else 422)
    assert answer.json()["detail"].startswith(sentence)
    assert api.manager.calls == []
    assert (await client.get("/api/syncs")).json() == [sync]


async def test_more_validation(client, servers):
    async def sentence(**body):
        answer = await client.post("/api/syncs", json={"name": "New", "members": members(servers)} | body)
        assert answer.status_code == 422
        return answer.json()["detail"]

    twice = await sentence(members=members([1, 1]))
    assert twice == "The same album is in this sync twice. Choose a different one"
    assert await sentence(members=members([1, 9])) == "One of the servers does not exist anymore. Choose another one"
    assert await sentence(members=members(servers)[:1]) == "A sync needs 2 to 20 albums"
    assert (
        await sentence(members=members([1] * 21, *["both"] * 21, albums=map(str, range(21))))
        == "A sync needs 2 to 20 albums"
    )
    assert await sentence(name="") == "The name needs 1 to 80 characters"
    assert await sentence(interval_minutes=0) == "The interval can be 1 minute to 7 days"
    assert await sentence(interval_minutes=10081) == "The interval can be 1 minute to 7 days"
    assert await sentence(members=members(servers, "both", "none")) == "This request is incomplete or not valid"


async def test_same_album_through_two_accounts(client, servers):
    second = await client.post("/api/servers", json={"name": "Home 2", "url": HOME, "api_key": "bob"})
    body = {"name": "New", "members": members([servers[0], second.json()["id"]])}
    assert "twice" in (await client.post("/api/syncs", json=body)).json()["detail"]


async def test_viewer_album_may_send(client, servers):
    body = {"name": "New", "members": members(servers, "send", "receive", albums=(VIEWER, EDITOR))}
    assert (await client.post("/api/syncs", json=body)).status_code == 200


async def test_preview(client, servers):
    answer = await client.post("/api/syncs/preview", json={"members": members(servers)})
    expected = {"album_id": EDITOR, "asset_count": 2, "will_receive": 1}
    assert answer.json() == {"members": [{"server_id": id} | expected for id in servers]}


async def test_pause_and_resume(api, client, sync):
    api.manager.pretend_running(1)
    assert (await client.get("/api/syncs/1")).json()["progress"]["total"] == 3
    paused = (await client.patch("/api/syncs/1", json={"enabled": False})).json()
    assert (paused["enabled"], paused["next_run_at"], paused["progress"]) == (False, None, None)
    assert api.manager.calls == [("cancel", 1)] and api.published == [1]
    api.manager.calls.clear()
    assert (await client.patch("/api/syncs/1", json={"enabled": True})).json()["enabled"] is True
    assert api.manager.calls[-1] == ("run", 1)


async def test_change_while_running(api, client, sync):
    api.manager.pretend_running(1)
    same = {"members": members([1, 2]), "mirror_removals": False, "enabled": True}
    changed = await client.patch("/api/syncs/1", json={"name": "New", "interval_minutes": 30} | same)
    assert (changed.json()["name"], changed.json()["interval_minutes"]) == ("New", 30)
    assert api.manager.calls == []
    await client.patch("/api/syncs/1", json={"mirror_removals": True})
    assert api.manager.calls == [("cancel", 1), ("run", 1)]


async def test_interval_moves_the_next_run(client, sync):
    with new_session.begin() as db:
        db.get(Sync, 1).last_checked_at = now()
    changed = (await client.patch("/api/syncs/1", json={"interval_minutes": 60})).json()
    parse = datetime.fromisoformat
    assert (parse(changed["next_run_at"]) - parse(changed["last_checked_at"])).total_seconds() == 3600


async def test_mirroring_with_an_end(api, client, servers, sync):
    end = now() + timedelta(days=7)
    changed = await client.patch("/api/syncs/1", json={"mirror_removals": True, "mirror_until": end.isoformat()})
    assert datetime.fromisoformat(changed.json()["mirror_until"]) == end
    assert (await client.patch("/api/syncs/1", json={"name": "New"})).json()["mirror_until"] is not None

    # No end
    api.manager.calls.clear()
    changed = (await client.patch("/api/syncs/1", json={"mirror_removals": True})).json()
    assert (changed["mirror_removals"], changed["mirror_until"]) == (True, None)
    assert api.manager.calls == []

    # Over
    with new_session.begin() as db:
        db.get(Sync, 1).mirror_until = now() - timedelta(seconds=1)
    over = (await client.get("/api/syncs/1")).json()
    assert (over["mirror_removals"], over["mirror_until"]) == (False, None)

    body = {"mirror_removals": True, "mirror_until": (now() - timedelta(days=1)).isoformat()}
    late = await client.patch("/api/syncs/1", json=body)
    assert (late.status_code, late.json()["detail"]) == (422, "The end date has to be in the future")


async def test_changed_members_keep_their_row(api, client, servers, sync):
    new = members(servers, "receive", "both", albums=("new", EDITOR))
    changed = (await client.patch("/api/syncs/1", json={"members": new})).json()
    assert {(m["album_id"], m["server_id"], m["mode"]) for m in changed["members"]} == {
        ("new", servers[0], "receive"),
        (EDITOR, servers[1], "both"),
    }
    assert sync["members"][1] in changed["members"]
    with new_session() as db:
        assert db.query(Member).count() == 2
    assert api.manager.calls == [("cancel", 1), ("run", 1)]


async def test_known_members_are_not_looked_up(api, client, servers, sync):
    api.servers.down.add("home.example")
    api.servers.requests.clear()
    changed = await client.patch("/api/syncs/1", json={"members": members(servers, "send", "both")})
    assert changed.status_code == 200
    assert api.servers.requests == []
    answer = await client.patch("/api/syncs/1", json={"members": members(servers, "both", "both")})
    assert answer.json()["detail"] == "Home did not answer"


async def test_run_stop_delete(api, client, sync):
    assert (await client.post("/api/syncs/1/run")).status_code == 202
    assert (await client.post("/api/syncs/1/stop")).status_code == 204
    assert (await client.delete("/api/syncs/1")).status_code == 204
    assert api.manager.calls == [("run", 1), ("cancel", 1), ("cancel", 1)]
    assert api.published == [1, 1, 1]
    for method, path in (
        ("GET", ""),
        ("PATCH", ""),
        ("DELETE", ""),
        ("POST", "/run"),
        ("POST", "/stop"),
        ("GET", "/runs"),
    ):
        answer = await client.request(method, f"/api/syncs/1{path}", json={} if method == "PATCH" else None)
        assert (answer.status_code, answer.json()["detail"]) == (404, "This sync does not exist anymore")


async def test_runs(client, sync):
    with new_session.begin() as db:
        db.add_all(Run(sync_id=1, status="success", added=number, finished_at=now()) for number in range(60))
        db.add(Run(sync_id=1, status="partial", issues=[Issue(server_name="Away", filename="a.jpg", message="Full")]))
    runs = (await client.get("/api/syncs/1/runs")).json()
    assert [run["id"] for run in runs] == list(range(61, 11, -1))
    assert (await client.get("/api/syncs/1")).json()["last_run"] == runs[0]
    detail = (await client.get("/api/syncs/1/runs/61")).json()
    assert detail == runs[0] | {"issues": [{"server_name": "Away", "filename": "a.jpg", "message": "Full"}]}
    for path in ("/api/syncs/1/runs/99", "/api/syncs/2/runs/61"):
        assert (await client.get(path)).json() == {"detail": "This run does not exist anymore"}


async def test_queries_do_not_grow_with_syncs(client, servers, sync):
    engine, statements = new_session.kw["bind"], []

    def count(*args):
        statements.append(args[2])

    event.listen(engine, "before_cursor_execute", count)
    await client.get("/api/syncs")
    few = len(statements)
    for number in range(5):
        await client.post("/api/syncs", json={"name": f"Sync {number}", "members": members(servers)})
    statements.clear()
    assert len((await client.get("/api/syncs")).json()) == 6
    assert len(statements) == few


async def read_event(lines):
    kind = None
    async for line in lines:
        if line.startswith(":"):
            return "comment", line
        if line.startswith("event: "):
            kind = line.removeprefix("event: ")
        if line.startswith("data: "):
            return kind, json.loads(line.removeprefix("data: "))


async def test_events(api, client, sync, monkeypatch):
    monkeypatch.setattr(events, "PING_SECONDS", 0.2)
    api.app.state.bus = bus = EventBus()
    server = uvicorn.Server(uvicorn.Config(api.app, port=0, lifespan="off", log_level="error"))
    serving = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.01)
    url = f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}/api/events"
    cookies = {auth.COOKIE: client.cookies[auth.COOKIE]}
    async with httpx.AsyncClient(timeout=5) as browser:
        assert (await browser.get(url)).status_code == 401
        async with browser.stream("GET", url, cookies=cookies) as answer, asyncio.timeout(5):
            assert answer.headers["content-type"].startswith("text/event-stream")
            lines = answer.aiter_lines()
            assert (await read_event(lines))[0] == "comment"
            assert await read_event(lines) == ("sync", sync)
            assert await read_event(lines) == ("comment", ": ping")
            await client.patch("/api/syncs/1", json={"name": "Renamed"})
            while (received := await read_event(lines))[0] == "comment":
                pass
            assert received[0] == "sync" and received[1]["name"] == "Renamed"
            await client.delete("/api/syncs/1")
            while (received := await read_event(lines))[0] == "comment":
                pass
            assert received == ("removed", {"id": 1})
            await client.post("/api/auth/logout")
            assert [line async for line in lines if line and not line.startswith(":")] == []
    assert not bus._queues
    server.should_exit = True
    await serving
