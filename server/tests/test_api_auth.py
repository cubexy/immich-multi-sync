import sqlite3

import httpx
import pytest

from immich_multi_sync import __main__, auth, config, crypto, security
from tests.api_helpers import PASSWORD, code, set_up

WRONG = {"detail": auth.WRONG_LOGIN}


async def login(browser, secret, clock, password=PASSWORD, steps=0):
    return await browser.post("/api/auth/login", json={"password": password, "code": code(secret, clock, steps)})


async def state(browser):
    answer = (await browser.get("/api/auth/state")).json()
    return answer["setup_required"], answer["authenticated"]


async def test_setup(api):
    async with api.client() as browser:
        assert await state(browser) == (True, False)
        assert (await browser.get("/api/syncs")).status_code == 401
        assert (await browser.post("/api/auth/login", json={"password": "x", "code": "123456"})).status_code == 409

        answer = await browser.post("/api/auth/setup/totp", json={"password": "short"})
        assert answer.status_code == 422
        assert answer.json() == {"detail": "The password needs 10 to 256 characters"}
        body = {"password": PASSWORD, "code": "123456"}
        assert (await browser.post("/api/auth/setup", json=body)).status_code == 409

        totp = (await browser.post("/api/auth/setup/totp", json={"password": PASSWORD})).json()
        assert 'fill="#fff"' in totp["qr_svg"] and "viewBox" in totp["qr_svg"]
        assert totp["qr_svg"].startswith("<svg") and "xmlns=" in totp["qr_svg"]
        wrong = await browser.post(
            "/api/auth/setup", json={"password": PASSWORD, "code": code(totp["secret"], api.clock, 5)}
        )
        assert wrong.status_code == 403
        assert await state(browser) == (True, False)

        right = {"password": PASSWORD, "code": code(totp["secret"], api.clock)}
        done = await browser.post("/api/auth/setup", json=right)
        assert done.status_code == 204
        cookie = done.headers["set-cookie"].lower()
        assert "httponly" in cookie and "samesite=strict" in cookie and "secure" not in cookie
        assert await state(browser) == (False, True)
        assert (await browser.get("/api/syncs")).json() == []

        for path, data in (("/setup/totp", {"password": PASSWORD}), ("/setup", right)):
            again = await browser.post(f"/api/auth{path}", json=data)
            assert (again.status_code, again.json()["detail"]) == (409, "The login is already set up")
        assert (await login(browser, totp["secret"], api.clock)).status_code == 401  # code from setup

    database = (config.DATA_DIR / "immich-multi-sync.db").read_bytes()
    database += (config.DATA_DIR / "immich-multi-sync.db-wal").read_bytes()
    assert totp["secret"].encode() not in database
    assert browser.cookies[auth.COOKIE].encode() not in database


async def test_login(api, client):
    async with api.client(base_url="https://sync.test") as browser:
        assert (await login(browser, client.secret, api.clock, password="wrong password")).json() == WRONG
        assert (await login(browser, client.secret, api.clock, steps=3)).json() == WRONG
        assert (await login(browser, client.secret, api.clock, steps=-2)).json() == WRONG
        done = await login(browser, client.secret, api.clock)
        assert done.status_code == 204
        assert "secure" in done.headers["set-cookie"].lower()
        assert await state(browser) == (False, True)

        assert (await login(browser, client.secret, api.clock)).json() == WRONG
        assert (await login(browser, client.secret, api.clock, steps=1)).status_code == 204
        assert (await login(browser, client.secret, api.clock)).status_code == 401  # older than the last one

        cookie = browser.cookies[auth.COOKIE]
        assert (await browser.post("/api/auth/logout")).status_code == 204
        assert await state(browser) == (False, False)
        browser.cookies.set(auth.COOKIE, cookie)
        assert await state(browser) == (False, False)


async def test_session_expiry(api, client):
    day = 24 * 60 * 60
    for _ in range(3):
        api.clock.now += 29 * day
        assert (await client.get("/api/syncs")).status_code == 200
    api.clock.now += 31 * day
    assert (await client.get("/api/syncs")).status_code == 401
    assert (await login(client, client.secret, api.clock)).status_code == 204
    with sqlite3.connect(config.DATA_DIR / "immich-multi-sync.db") as db:
        assert db.execute("select count(*) from login_session").fetchone() == (1,)


async def test_throttling(api, client):
    async with api.client("203.0.113.5") as attacker:
        for minutes in (1, 2, 4, 8, 15, 15):
            while (answer := await login(attacker, client.secret, api.clock, "wrong password")).status_code == 401:
                pass
            assert answer.status_code == 429
            assert answer.headers["retry-after"] == str(minutes * 60)
            unit = "minute" if minutes == 1 else "minutes"
            assert answer.json() == {"detail": f"Too many attempts. Try again in {minutes} {unit}"}
            assert (await login(attacker, client.secret, api.clock)).status_code == 429
            api.clock.now += minutes * 60
        assert (await login(client, client.secret, api.clock)).status_code == 204
        assert (await login(attacker, client.secret, api.clock, steps=1)).status_code == 204
        assert (await login(attacker, client.secret, api.clock)).status_code == 401


@pytest.mark.parametrize(
    ("path", "extra"),
    [("/login", {}), ("/password", {"new_password": "another password"}), ("/totp", {}), ("/totp/confirm", {})],
)
async def test_everything_with_a_code_is_throttled(api, client, path, extra):
    body = {"password": "wrong password", "code": "000000"} | extra
    statuses = [(await client.post(f"/api/auth{path}", json=body)).status_code for _ in range(6)]
    assert 429 not in statuses[:5]
    assert statuses[5] == 429


async def test_setup_is_throttled(api):
    async with api.client() as browser:
        await browser.post("/api/auth/setup/totp", json={"password": PASSWORD})
        body = {"password": PASSWORD, "code": "000000"}
        assert [(await browser.post("/api/auth/setup", json=body)).status_code for _ in range(6)] == [403] * 5 + [429]
        await set_up(browser, api.clock)


def test_throttle_memory_is_bounded(monkeypatch):
    monkeypatch.setattr(security, "MAX_CLIENTS", 100)
    throttle = security.Throttle()
    for number in range(500):
        throttle.attempt(str(number))
    assert len(throttle.clients) == 100
    assert "499" in throttle.clients


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("203.0.113.5", "203.0.113.5"),
        ("::ffff:203.0.113.5", "203.0.113.5"),
        ("2001:db8:1:2:3:4:5:6", "2001:db8:1:2::/64"),
        ("nonsense" * 1000, "unknown"),
    ],
)
def test_client_address(host, expected):
    request = security.Request({"type": "http", "client": (host, 1)})
    assert security.client_address(request) == expected


async def test_password_change(api, client):
    async with api.client() as other:
        await login(other, client.secret, api.clock)
        body = {"password": PASSWORD, "code": code(client.secret, api.clock, 1), "new_password": "another password"}
        assert (await client.post("/api/auth/password", json=body | {"password": "wrong password"})).status_code == 403
        assert (await client.post("/api/auth/password", json=body | {"new_password": "short"})).json() == {
            "detail": "The new password needs 10 to 256 characters"
        }
        assert (await client.post("/api/auth/password", json=body)).status_code == 204
        assert await state(client) == (False, True)
        assert await state(other) == (False, False)
        api.clock.now += 60
        assert (await login(other, client.secret, api.clock)).status_code == 401
        assert (await login(other, client.secret, api.clock, "another password")).status_code == 204


async def test_new_authenticator(api, client):
    body = {"password": PASSWORD, "code": code(client.secret, api.clock)}
    new = (await client.post("/api/auth/totp", json=body)).json()["secret"]
    api.clock.now += 30
    async with api.client() as other:
        assert (await login(other, client.secret, api.clock)).status_code == 204
        foreign = await other.post("/api/auth/totp/confirm", json={"code": code(new, api.clock)})
        assert foreign.status_code == 409

        confirm = "/api/auth/totp/confirm"
        assert (await client.post(confirm, json={"code": code(client.secret, api.clock)})).status_code == 403
        assert (await client.post(confirm, json={"code": "12"})).json() == {"detail": "The code has six digits"}
        assert (await client.post(confirm, json={"code": code(new, api.clock)})).status_code == 204
        api.clock.now += 30
        assert (await login(other, client.secret, api.clock)).status_code == 401
        assert (await login(other, new, api.clock)).status_code == 204


async def test_reset_login_while_running(api, client, monkeypatch, capsys):
    await client.post("/api/servers", json={"name": "Home", "url": "https://home.example", "api_key": "anna"})
    monkeypatch.setattr("sys.argv", ["immich_multi_sync", "reset-login"])
    __main__.main()
    assert "set it up again" in capsys.readouterr().out
    assert await state(client) == (True, False)
    assert (await client.get("/api/servers")).status_code == 401
    await set_up(client, api.clock)
    assert [server["name"] for server in (await client.get("/api/servers")).json()] == ["Home"]


@pytest.mark.parametrize(
    ("headers", "blocked"),
    [
        ({"Sec-Fetch-Site": "cross-site"}, True),
        ({"Sec-Fetch-Site": "same-site"}, True),
        ({"Sec-Fetch-Site": "same-origin", "Origin": "https://behind-a-proxy.example"}, False),
        ({"Sec-Fetch-Site": "none"}, False),
        ({"Origin": "http://evil.example"}, True),
        ({"Origin": "http://sync.test:81"}, True),
        ({"Origin": "null"}, True),
        ({"Origin": "http://sync.test"}, False),
        ({}, False),
    ],
)
async def test_cross_site_requests(client, headers, blocked):
    answer = await client.post("/api/auth/logout", headers=headers)
    assert answer.status_code == (403 if blocked else 204)
    if blocked:
        assert answer.json() == {"detail": "This request came from another website and was blocked"}
        assert (await client.get("/api/syncs", headers=headers)).status_code == 200


async def test_changed_secret_key(api, client, monkeypatch):
    monkeypatch.setattr(config, "SECRET_KEY", "something else")
    crypto.fernet.cache_clear()
    answer = await login(client, client.secret, api.clock)
    assert answer.status_code == 500
    assert "SECRET_KEY" in answer.json()["detail"]


def test_secret_key_file(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "new")
    monkeypatch.setattr(config, "SECRET_KEY", None)
    crypto.fernet.cache_clear()
    token = crypto.encrypt("geheim")
    assert (tmp_path / "new/secret.key").stat().st_mode & 0o777 == 0o600
    crypto.fernet.cache_clear()
    assert crypto.decrypt(token) == "geheim"
    crypto.fernet.cache_clear()


async def test_unexpected_errors_are_json(api, client, monkeypatch):
    monkeypatch.setattr(api.manager, "progress", None)
    monkeypatch.setattr("immich_multi_sync.routes.syncs.load_syncs", None)
    answer = await client.get("/api/syncs")
    assert answer.status_code == 500
    assert answer.json() == {"detail": "Something went wrong. The log of this service has the details"}
    assert isinstance(answer, httpx.Response)
