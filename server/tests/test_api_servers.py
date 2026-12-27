import pytest

from immich_multi_sync.db import new_session
from immich_multi_sync.models import Server
from tests.api_helpers import AWAY, COVER, EDITOR, HOME, VIEWER


def server(name="Home", url=HOME, api_key="anna"):
    return {"name": name, "url": url, "api_key": api_key}


async def detail(answer, status):
    assert answer.status_code == status, answer.text
    return answer.json()["detail"]


@pytest.fixture
async def home(client):
    return (await client.post("/api/servers", json=server())).json()["id"]


def stored_key():
    with new_session() as db:
        return db.query(Server).one().api_key


async def test_check_saves_nothing(client):
    answer = await client.post("/api/servers/check", json={"url": f"{HOME}/api/", "api_key": " anna-limited "})
    found = answer.json()
    assert (found["url"], found["version"], found["user_name"]) == (HOME, "4.1.0", "Anna-Limited")
    assert "asset.upload" in found["missing_permissions"] and "album.read" not in found["missing_permissions"]
    assert (await client.get("/api/servers")).json() == []


async def test_add_and_list(client):
    added = await client.post("/api/servers", json=server(url="home.example"))
    assert added.status_code == 200
    assert added.json() == {
        "id": 1,
        "name": "Home",
        "url": HOME,
        "user_name": "Anna",
        "user_email": "anna@example.com",
        "version": "4.1.0",
        "error": None,
        "sync_count": 0,
    }
    assert (await client.get("/api/servers")).json() == [added.json()]
    assert stored_key() != "anna"


async def test_add_rejects(api, client, home):
    post = client.post
    assert "Asset.upload".lower() in await detail(await post("/api/servers", json=server(api_key="bob-limited")), 422)
    assert "rejected the API key" in await detail(await post("/api/servers", json=server(api_key="wrong")), 424)
    assert (
        await detail(await post("/api/servers", json=server("Again")), 409) == "This account is already added as Home"
    )
    assert "characters" in await detail(await post("/api/servers", json=server(api_key="schlüssel")), 422)
    assert "address" in await detail(await post("/api/servers", json=server(url="")), 424)
    api.servers.down.add("away.example")
    assert "did not answer" in await detail(await post("/api/servers/check", json=server(url=AWAY)), 424)
    api.servers.down.clear()
    api.servers.version = 2
    assert "newer is needed" in await detail(await post("/api/servers/check", json=server(url=AWAY)), 424)


@pytest.mark.parametrize(
    ("change", "sentence"),
    [
        ({"name": " "}, "The name needs 1 to 80 characters"),
        ({"name": "x" * 81}, "The name needs 1 to 80 characters"),
        ({"url": None}, "Enter the address of the server"),
        ({"api_key": " "}, "Enter the API key"),
    ],
)
async def test_validation(client, change, sentence):
    assert await detail(await client.post("/api/servers", json=server() | change), 422) == sentence


async def test_rename_does_not_contact_the_server(api, client, home):
    api.servers.requests.clear()
    answer = await client.patch(f"/api/servers/{home}", json={"name": "Attic", "url": f"{HOME}/", "api_key": ""})
    assert answer.json()["name"] == "Attic"
    assert api.servers.requests == []


async def test_saved_key_never_goes_to_another_address(api, client, home):
    api.servers.requests.clear()
    for url in (AWAY, "http://home.example", f"{HOME}:8443"):
        answer = await client.patch(f"/api/servers/{home}", json={"url": url})
        assert await detail(answer, 422) == "Enter the API key again, because the address changed"
    assert api.servers.requests == []


async def test_failed_change_keeps_the_old_values(api, client, home):
    before = stored_key()
    change = {"name": "New", "url": AWAY, "api_key": "wrong"}
    await detail(await client.patch(f"/api/servers/{home}", json=change), 424)
    assert (await client.get("/api/servers")).json()[0]["name"] == "Home"
    assert stored_key() == before


async def test_new_key_and_address(client, home):
    changed = (await client.patch(f"/api/servers/{home}", json={"url": AWAY, "api_key": "bob"})).json()
    assert (changed["url"], changed["user_name"], changed["name"]) == (AWAY, "Bob", "Home")
    assert (await client.patch(f"/api/servers/{home}", json={"api_key": "bob"})).status_code == 200


async def test_delete(api, client, home):
    away = (await client.post("/api/servers", json=server("Away", AWAY))).json()["id"]
    members = [{"server_id": id, "album_id": EDITOR} for id in (home, away)]
    sync = (await client.post("/api/syncs", json={"name": "Family", "members": members})).json()["id"]
    assert [item["sync_count"] for item in (await client.get("/api/servers")).json()] == [1, 1]
    api.published.clear()
    assert (await client.patch(f"/api/servers/{home}", json={"name": "Attic"})).json()["sync_count"] == 1
    assert api.published == [sync]
    sentence = await detail(await client.delete(f"/api/servers/{home}"), 409)
    assert sentence == "This server is still used by Family. Remove it there first"
    await client.delete(f"/api/syncs/{sync}")
    assert (await client.delete(f"/api/servers/{home}")).status_code == 204
    assert await detail(await client.delete(f"/api/servers/{home}"), 404) == "This server does not exist anymore"


async def test_albums_and_error(api, client, home):
    albums = (await client.get(f"/api/servers/{home}/albums")).json()
    assert [(album["id"], album["can_edit"]) for album in albums] == [(EDITOR, True), (VIEWER, False)]
    assert albums[0] == {
        "id": EDITOR,
        "name": "Album-Editor",
        "owner_name": "Olga",
        "asset_count": 2,
        "cover_asset_id": COVER,
        "can_edit": True,
    }
    api.servers.down.add("home.example")
    sentence = await detail(await client.get(f"/api/servers/{home}/albums"), 424)
    assert sentence == "Home did not answer"
    assert (await client.get("/api/servers")).json()[0]["error"] == sentence
    api.servers.down.clear()
    await client.get(f"/api/servers/{home}/albums")
    assert (await client.get("/api/servers")).json()[0]["error"] is None
    assert (await client.get("/api/servers/99/albums")).status_code == 404


async def test_thumbnail(api, client, home):
    path = f"/api/servers/{home}/assets/{COVER}/thumbnail"
    answer = await client.get(path)
    assert (answer.content, answer.headers["content-type"]) == (b"picture", "image/webp")
    assert answer.headers["cache-control"] == "private, max-age=86400"
    assert api.servers.thumbnail_size == "thumbnail"
    assert (await client.get(f"{path}?size=preview")).status_code == 200
    assert api.servers.thumbnail_size == "preview"
    assert (await client.get(f"{path}?size=original")).status_code == 422
    assert (await client.get(f"/api/servers/{home}/assets/..%2Fusers/thumbnail")).status_code in (404, 422)
    assert (await client.get(f"/api/servers/{home}/assets/me/thumbnail")).status_code == 422
    for thumbnail in ((b"<script>", "text/html"), (b"<svg/>", "image/svg+xml"), (b"x" * 11_000_000, "image/webp")):
        api.servers.thumbnail = thumbnail
        assert (await client.get(path)).status_code == 404
