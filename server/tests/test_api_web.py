import base64
import hashlib

import httpx
import pytest

from immich_multi_sync import config, main
from immich_multi_sync.security import page_policy

SCRIPT = 'window.ready = "ä" && 1 < 2;'
PAGE = f'<!doctype html><html><head><script>{SCRIPT}</script><script src="/assets/a.js"></script></head></html>'


@pytest.fixture
async def web(api):
    root = config.WEB_DIR
    (root / "assets").mkdir(parents=True)
    (root / "index.html").write_text(PAGE)
    (root / "assets/a-123.js").write_text("export {}")
    (root / "favicon.svg").write_text("<svg/>")
    (root.parent / "secret.txt").write_text("secret")
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(main.create_app()), base_url="http://sync.test"
    ) as browser:
        yield browser


def test_page_policy():
    digest = base64.b64encode(hashlib.sha256(SCRIPT.encode()).digest()).decode()
    scripts = next(part for part in page_policy(PAGE).split("; ") if part.startswith("script-src"))
    assert scripts == f"script-src 'self' 'sha256-{digest}'"


async def test_pages(web):
    for path in ("/", "/index.html", "/syncs/4", "/assets", "/new?x=1"):
        answer = await web.get(path)
        assert (answer.status_code, answer.text) == (200, PAGE), path
        assert answer.headers["cache-control"] == "no-cache"
        assert "'sha256-" in answer.headers["content-security-policy"]
        assert answer.headers["x-content-type-options"] == "nosniff"
    assert (await web.head("/syncs/4")).status_code == 200


async def test_files(web):
    asset = await web.get("/assets/a-123.js")
    assert asset.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert "javascript" in asset.headers["content-type"]
    icon = await web.get("/favicon.svg")
    assert (icon.text, icon.headers["cache-control"]) == ("<svg/>", "no-cache")
    assert "'none'" in icon.headers["content-security-policy"]
    missing = await web.get("/assets/old-999.js")
    assert missing.status_code == 404
    assert "cache-control" not in missing.headers


@pytest.mark.parametrize(
    "path", ["/../secret.txt", "/%2e%2e/secret.txt", "/..%2fsecret.txt", "/assets/..%2f..%2fsecret.txt"]
)
async def test_no_path_traversal(web, path):
    request = web.build_request("GET", "/")
    request.url = request.url.copy_with(raw_path=path.encode())
    answer = await web.send(request)
    assert "secret" not in answer.text


async def test_unknown_api_paths(web):
    for method, path in (("GET", "/api/nothing"), ("POST", "/api/nothing"), ("GET", "/api/"), ("PUT", "/api/health")):
        answer = await web.request(method, path)
        assert (answer.status_code, answer.json()) == (404, {"detail": "This address does not exist"})


async def test_health_and_missing_build(api):
    async with api.client() as browser:
        health = await browser.get("/api/health")
        assert (health.status_code, health.headers["cache-control"]) == (204, "no-store")
        assert (await browser.get("/")).status_code == 404


async def test_large_bodies_are_refused(api):
    async with api.client() as browser:
        assert (await browser.post("/api/auth/login", content=b"x" * 2_000_000)).status_code == 413
