import base64
import hashlib
import time
from dataclasses import dataclass, field
from datetime import datetime

import httpx

SYNC_PERMISSIONS = [
    "album.read",
    "asset.read",
    "asset.view",
    "asset.download",
    "asset.upload",
    "albumAsset.create",
    "albumAsset.delete",
    "user.read",
]


def sha1(content: bytes) -> str:
    return base64.b64encode(hashlib.sha1(content).digest()).decode()


@dataclass
class Account:
    """One Immich user with an API key."""

    url: str
    key: str
    id: str = ""
    http: httpx.Client = field(init=False, repr=False)

    def __post_init__(self):
        self.http = httpx.Client(
            base_url=f"{self.url}/api/", headers={"x-api-key": self.key}, timeout=60, event_hooks={"response": [check]}
        )

    def call(self, method: str, path: str, **options):
        response = self.http.request(method, path, **options)
        return response.json() if response.content else None

    # Accounts
    def new_user(self, name: str, email: str) -> "Account":
        user = self.call("POST", "admin/users", json={"name": name, "email": email, "password": "immich-e2e"})
        with httpx.Client(base_url=f"{self.url}/api/", event_hooks={"response": [check]}) as http:
            token = http.post("auth/login", json={"email": email, "password": "immich-e2e"}).json()["accessToken"]
            http.headers["Authorization"] = f"Bearer {token}"
            key = http.post("api-keys", json={"name": "e2e", "permissions": ["all"]}).json()["secret"]
        return Account(self.url, key, user["id"])

    def new_key(self, permissions: list[str] = SYNC_PERMISSIONS) -> tuple[str, str]:
        key = self.call("POST", "api-keys", json={"name": "Multi sync", "permissions": permissions})
        return key["id"], key["secret"]

    def revoke_key(self, key_id: str) -> None:
        self.call("DELETE", f"api-keys/{key_id}")

    def delete_user(self, user: "Account") -> None:
        self.call("DELETE", f"admin/users/{user.id}", json={"force": True})

    # Photos
    def upload(self, name: str, content: bytes, taken: datetime, live_video_id: str | None = None) -> str:
        data = {"filename": name, "fileCreatedAt": taken.isoformat(), "fileModifiedAt": taken.isoformat()}
        if live_video_id:
            data["livePhotoVideoId"] = live_video_id
        return self.call("POST", "assets", data=data, files={"assetData": (name, content)})["id"]

    def asset(self, asset_id: str) -> dict:
        return self.call("GET", f"assets/{asset_id}")

    def original(self, asset_id: str) -> bytes:
        return self.http.get(f"assets/{asset_id}/original").content

    def trash(self, *asset_ids: str) -> None:
        self.call("DELETE", "assets", json={"ids": asset_ids})

    def restore(self, *asset_ids: str) -> None:
        self.call("POST", "trash/restore/assets", json={"ids": asset_ids})

    def library(self, **filters) -> list[dict]:
        found, page = [], 1
        while page:
            assets = self.call("POST", "search/metadata", json={"page": page, "size": 1000, **filters})["assets"]
            found += assets["items"]
            page = int(assets["nextPage"] or 0)
        return list({asset["id"]: asset for asset in found}.values())

    def timeline(self) -> set[str]:
        buckets = self.call("GET", "timeline/buckets", params={"visibility": "timeline"})
        return {
            asset_id
            for bucket in buckets
            for asset_id in self.call(
                "GET", "timeline/bucket", params={"visibility": "timeline", "timeBucket": bucket["timeBucket"]}
            )["id"]
        }

    # Albums
    def new_album(self, name: str, asset_ids: list[str], share_with: "Account", role: str = "editor") -> str:
        users = [{"userId": share_with.id, "role": role}]
        return self.call("POST", "albums", json={"albumName": name, "albumUsers": users, "assetIds": asset_ids})["id"]

    def add(self, album_id: str, *asset_ids: str) -> None:
        results = self.call("PUT", f"albums/{album_id}/assets", json={"ids": asset_ids})
        assert all(result["success"] for result in results), results

    def remove(self, album_id: str, *asset_ids: str) -> None:
        results = self.call("DELETE", f"albums/{album_id}/assets", json={"ids": asset_ids})
        assert all(result["success"] for result in results), results

    def album(self, album_id: str) -> list[dict]:
        return self.library(albumIds=[album_id])


def check(response: httpx.Response) -> None:
    if response.is_error:
        response.read()
        raise AssertionError(
            f"{response.request.method} {response.request.url}: {response.status_code} {response.text}"
        )


def wait_until(condition, timeout: float = 60, message: str = "nothing happened"):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if result := condition():
            return result
        time.sleep(0.3)
    raise AssertionError(f"{message} within {timeout} s")
