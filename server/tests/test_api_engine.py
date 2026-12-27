import asyncio

import httpx

from immich_multi_sync import main
from tests.api_helpers import set_up
from tests.fake_immich import FakeImmich, transport


async def test_whole_way(folders, clock):
    home, away = FakeImmich("home.example"), FakeImmich("away.example", (3, 0, 0))
    albums = [home.album("Family"), away.album("Familie")]
    home.photo(albums[0], "beach")
    away.photo(albums[1], "forest")
    app = main.create_app(transport(home, away))
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://sync.test") as browser,
    ):
        await set_up(browser, clock)
        members = []
        for server, album in zip((home, away), albums, strict=True):
            body = {"name": server.url, "url": server.url, "api_key": server.key}
            added = await browser.post("/api/servers", json=body)
            assert added.status_code == 200, added.text
            path = f"/api/servers/{added.json()['id']}"
            assert [a["id"] for a in (await browser.get(f"{path}/albums")).json()] == [album.id]
            members.append({"server_id": added.json()["id"], "album_id": album.id})
        preview = (await browser.post("/api/syncs/preview", json={"members": members})).json()
        assert [member["will_receive"] for member in preview["members"]] == [1, 1]

        async def finished():
            async with asyncio.timeout(10):
                while (sync := (await browser.get("/api/syncs/1")).json())["progress"]:
                    await asyncio.sleep(0.01)
            return sync

        started = await browser.post("/api/syncs", json={"name": "Family", "members": members})
        assert started.json()["last_run"]["status"] == "running"
        sync = await finished()
        assert (sync["last_run"]["status"], sync["last_run"]["added"]) == ("success", 2)
        assert sorted(home.contents(albums[0])) == sorted(away.contents(albums[1]))

        cover = (await finished())["members"][0]["cover_asset_id"]
        if cover:
            assert (await browser.get(f"/api/servers/1/assets/{cover}/thumbnail")).status_code == 200

        home.photo(albums[0], "lake")
        paused = (await browser.patch("/api/syncs/1", json={"enabled": False})).json()
        assert (paused["enabled"], paused["next_run_at"]) == (False, None)
        assert (await browser.patch("/api/syncs/1", json={"enabled": True})).json()["last_run"]["status"] == "running"
        assert (await finished())["last_run"]["added"] == 1
        assert len(away.contents(albums[1])) == 3
        assert (await browser.post("/api/syncs/1/run")).status_code == 202
        assert (await browser.delete("/api/syncs/1")).status_code == 204
        assert (await browser.get("/api/syncs")).json() == []
        assert len(away.contents(albums[1])) == 3
