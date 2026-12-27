import asyncio
import base64
import hashlib
import shutil
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from os.path import splitext
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

REQUIRED_PERMISSIONS = [
    "album.read",
    "asset.read",
    "asset.view",
    "asset.download",
    "asset.upload",
    "albumAsset.create",
    "albumAsset.delete",
    "user.read",
]
MIN_MAJOR = 3
PAGE_SIZE = 1000
RETRY_DELAYS = [1, 4]
RETRY_STATUS = {429, 502, 503, 504}
MIN_FREE_BYTES = 200 * 1024**2
MAX_THUMBNAIL_BYTES = 10 * 1024**2
TIMEOUT = httpx.Timeout(60, connect=10)
QUICK_TIMEOUT = httpx.Timeout(10, connect=5)
# A proxy may collect the whole file before Immich gets to answer
UPLOAD_TIMEOUT = httpx.Timeout(60, connect=10, read=900)

OnBytes = Callable[[int], None]


class ImmichError(Exception):
    """The message is shown to people. Fatal means that the next request would fail as well."""

    def __init__(self, message: str, status: int | None = None, fatal: bool = False):
        super().__init__(message)
        self.status = status
        self.fatal = fatal


@dataclass
class CheckResult:
    version: str
    user_id: str
    user_name: str
    user_email: str
    missing_permissions: list[str]


@dataclass
class Album:
    id: str
    name: str
    owner_name: str
    asset_count: int
    cover_asset_id: str | None
    can_edit: bool


@dataclass(slots=True)
class Asset:
    id: str
    checksum: str
    filename: str
    created_at: str
    modified_at: str
    live_video_id: str | None
    external: bool
    hidden: bool
    trashed: bool
    offline: bool
    extracted: bool

    @classmethod
    def parse(cls, data: dict) -> "Asset":
        path, name = data["originalPath"], data["originalFileName"]
        return cls(
            id=data["id"],
            checksum=data["checksum"],
            filename=name if splitext(name)[1] else name + splitext(path)[1],
            created_at=data["fileCreatedAt"],
            modified_at=data["fileModifiedAt"],
            live_video_id=data.get("livePhotoVideoId"),
            external=bool(data.get("libraryId")),
            hidden=data["visibility"] == "hidden",
            trashed=data["isTrashed"],
            offline=data["isOffline"],
            extracted="/encoded-video/" in path,
        )


@dataclass
class Owned:
    asset_id: str
    trashed: bool


def normalize_url(url: str) -> str:
    url = url.strip()
    parts = urlsplit(url if "://" in url else f"https://{url}")
    host = parts.netloc.rpartition("@")[2].lower()
    try:
        valid = parts.scheme in ("http", "https") and parts.hostname and (parts.port is None or parts.port)
        httpx.URL(f"{parts.scheme}://{host}")
    except (ValueError, httpx.InvalidURL):
        valid = False
    if not valid or " " in host:
        raise ImmichError("Enter the address of the server, for example https://photos.example.com")
    return f"{parts.scheme}://{host}"


class UploadFile:
    def __init__(self, file, on_bytes: OnBytes | None):
        self.file = file
        self.on_bytes = on_bytes

    def fileno(self) -> int:
        return self.file.fileno()

    def seek(self, position: int) -> int:
        return self.file.seek(position)

    def read(self, size: int) -> bytes:
        chunk = self.file.read(size)
        if self.on_bytes:
            self.on_bytes(len(chunk))
        return chunk


class Immich:
    def __init__(
        self, url: str, api_key: str, transport: httpx.AsyncBaseTransport | None = None, name: str | None = None
    ):
        self.url = url
        self.name = name or urlsplit(url).netloc
        self._user_id: str | None = None
        self._client = httpx.AsyncClient(
            base_url=f"{url}/api", headers={"x-api-key": api_key}, timeout=TIMEOUT, transport=transport
        )

    async def __aenter__(self) -> "Immich":
        return self

    async def __aexit__(self, *_) -> None:
        await self.close()

    async def close(self) -> None:
        await self._client.aclose()

    async def check(self, patient: bool = False) -> CheckResult:
        """Patient repeats failed requests, which takes too long while someone waits."""
        version = await self.version(patient)
        granted = (await self._request("GET", "/api-keys/me", patient=patient))["permissions"]
        missing = [] if "all" in granted else [name for name in REQUIRED_PERMISSIONS if name not in granted]
        user = {} if "user.read" in missing else await self._request("GET", "/users/me", patient=patient)
        return CheckResult(version, user.get("id", ""), user.get("name", ""), user.get("email", ""), missing)

    async def version(self, patient: bool = True) -> str:
        try:
            version = await self._request("GET", "/server/version", patient=patient)
            major, minor, patch = version["major"], version["minor"], version["patch"]
        except ImmichError as error:
            if error.fatal or error.status in (None, 504):
                raise
            raise ImmichError(f"There is no Immich server at {self.url}", fatal=True) from None
        except (KeyError, TypeError):
            raise ImmichError(f"There is no Immich server at {self.url}", fatal=True) from None
        if major < MIN_MAJOR:
            message = f"{self.name} runs Immich {major}.{minor}.{patch}, but version {MIN_MAJOR} or newer is needed"
            raise ImmichError(message, fatal=True)
        return f"{major}.{minor}.{patch}"

    async def albums(self) -> list[Album]:
        user_id = await self._own_id()
        return [self._album(data, user_id) for data in await self._request("GET", "/albums")]

    async def album(self, album_id: str) -> Album:
        user_id = await self._own_id()
        return self._album(await self._album_request("GET", f"/albums/{album_id}"), user_id)

    async def assets(self, album_id: str) -> dict[str, Asset]:
        assets = {}
        page = 1
        while page:
            body = {"albumIds": [album_id], "page": page, "size": PAGE_SIZE}
            result = (await self._album_request("POST", "/search/metadata", json=body))["assets"]
            assets |= {item["id"]: Asset.parse(item) for item in result["items"]}
            page = int(result["nextPage"]) if result["nextPage"] else None
        return assets

    async def find_in_album(self, album_id: str, asset_id: str) -> Asset | None:
        body = {"id": asset_id, "albumIds": [album_id], "withDeleted": True}
        items = (await self._album_request("POST", "/search/metadata", json=body))["assets"]["items"]
        return Asset.parse(items[0]) if items else None

    async def asset(self, asset_id: str) -> Asset | None:
        try:
            return Asset.parse(await self._request("GET", f"/assets/{asset_id}"))
        except ImmichError as error:
            if error.status in (400, 404):
                return None
            raise

    async def owned(self, checksums: list[str]) -> dict[str, Owned]:
        """Which of these files the own library already has, by checksum."""
        owned = {}
        for start in range(0, len(checksums), PAGE_SIZE):
            chunk = checksums[start : start + PAGE_SIZE]
            body = {"assets": [{"id": checksum, "checksum": checksum} for checksum in chunk]}
            results = (await self._request("POST", "/assets/bulk-upload-check", json=body))["results"]
            owned |= {r["id"]: Owned(r["assetId"], bool(r.get("isTrashed"))) for r in results if r.get("assetId")}
        return owned

    async def thumbnail(self, asset_id: str, size: str) -> tuple[bytes, str]:
        async def read(response: httpx.Response) -> tuple[bytes, str]:
            content = bytearray()
            async for chunk in response.aiter_bytes():
                content += chunk
                if len(content) > MAX_THUMBNAIL_BYTES:
                    raise ImmichError(f"{self.name} sent a preview that is too large", 404)
            return bytes(content), response.headers.get("content-type", "image/jpeg")

        return await self._send("GET", f"/assets/{asset_id}/thumbnail", read, params={"size": size})

    async def download(self, asset_id: str, path: Path, on_bytes: OnBytes | None = None) -> str:
        """Saves the original and returns the checksum of what arrived."""

        async def save(response: httpx.Response) -> str:
            size = int(response.headers.get("content-length", 0))
            if shutil.disk_usage(path.parent).free < size + MIN_FREE_BYTES:
                raise ImmichError("There is not enough free disk space for this file in the data folder")
            digest = hashlib.sha1(usedforsecurity=False)
            with path.open("wb") as file:
                async for chunk in response.aiter_bytes():
                    file.write(chunk)
                    digest.update(chunk)
                    if on_bytes:
                        on_bytes(len(chunk))
            return base64.b64encode(digest.digest()).decode()

        try:
            return await self._send("GET", f"/assets/{asset_id}/original", save)
        except ImmichError as error:
            if error.status not in (400, 404):
                raise
            raise ImmichError(f"The original file is not available on {self.name}", error.status) from None
        except OSError as error:
            raise ImmichError(f"The file could not be saved in the data folder: {error.strerror}") from error

    async def upload(
        self,
        path: Path,
        filename: str,
        created_at: str,
        modified_at: str,
        live_video_id: str | None = None,
        hidden: bool = False,
        on_bytes: OnBytes | None = None,
    ) -> str:
        data = {"filename": filename, "fileCreatedAt": created_at, "fileModifiedAt": modified_at}
        if live_video_id:
            data["livePhotoVideoId"] = live_video_id
        if hidden:
            data["visibility"] = "hidden"
        with path.open("rb") as file:
            files = {"assetData": (filename, UploadFile(file, on_bytes))}
            return (await self._request("POST", "/assets", data=data, files=files, timeout=UPLOAD_TIMEOUT))["id"]

    async def add(self, album_id: str, asset_ids: list[str]) -> dict[str, str | None]:
        """Adds assets to the album and returns the error of each, None for success."""
        return await self._change_album("PUT", album_id, asset_ids)

    async def remove(self, album_id: str, asset_ids: list[str]) -> dict[str, str | None]:
        """Takes assets out of the album and returns the error of each, None for success."""
        return await self._change_album("DELETE", album_id, asset_ids)

    async def _change_album(self, method: str, album_id: str, asset_ids: list[str]) -> dict[str, str | None]:
        results = await self._album_request(method, f"/albums/{album_id}/assets", json={"ids": asset_ids})
        return {result["id"]: None if result["success"] else result.get("error", "unknown") for result in results}

    async def _own_id(self) -> str:
        if not self._user_id:
            self._user_id = (await self._request("GET", "/users/me"))["id"]
        return self._user_id

    def _album(self, data: dict, user_id: str) -> Album:
        users = data["albumUsers"]
        return Album(
            id=data["id"],
            name=data["albumName"],
            owner_name=next((entry["user"]["name"] for entry in users if entry["role"] == "owner"), ""),
            asset_count=data["assetCount"],
            cover_asset_id=data["albumThumbnailAssetId"],
            can_edit=any(entry["user"]["id"] == user_id and entry["role"] != "viewer" for entry in users),
        )

    async def _album_request(self, method: str, path: str, **options) -> Any:
        try:
            return await self._request(method, path, **options)
        except ImmichError as error:
            if error.status not in (400, 404):
                raise
            message = f"The album does not exist on {self.name} anymore or is no longer shared with the sync user"
            raise ImmichError(message, error.status, fatal=True) from None

    async def _request(self, method: str, path: str, **options) -> Any:
        async def read(response: httpx.Response) -> Any:
            await response.aread()
            try:
                return response.json()
            except ValueError:
                raise ImmichError(
                    f"{self.name} sent an answer that does not come from Immich", response.status_code
                ) from None

        return await self._send(method, path, read, **options)

    async def _send(
        self, method: str, path: str, read: Callable[[httpx.Response], Awaitable], patient: bool = True, **options
    ) -> Any:
        if not patient:
            options["timeout"] = QUICK_TIMEOUT
        for delay in [*RETRY_DELAYS, None] if patient else [None]:
            try:
                async with self._client.stream(method, path, **options) as response:
                    if response.is_success:
                        return await read(response)
                    await response.aread()
                    error = self._status_error(response)
                    if response.status_code not in RETRY_STATUS:
                        raise error
            except httpx.RequestError as cause:
                error = self._network_error(cause)
            if delay is None:
                raise error
            await asyncio.sleep(delay)

    def _network_error(self, cause: httpx.RequestError) -> ImmichError:
        if "CERTIFICATE_VERIFY_FAILED" in str(cause):
            return ImmichError(f"The security certificate of {self.name} is not valid", fatal=True)
        if isinstance(cause, httpx.ConnectError | httpx.ConnectTimeout):
            return ImmichError(f"{self.name} did not answer", fatal=True)
        return ImmichError(f"The connection to {self.name} was interrupted")

    def _status_error(self, response: httpx.Response) -> ImmichError:
        status = response.status_code
        try:
            detail = response.json()["message"]
        except (ValueError, KeyError, TypeError):
            detail = ""
        if response.is_redirect:
            target = response.url.join(response.headers.get("location", ""))
            address = f"{target.scheme}://{target.netloc.decode()}"
            return ImmichError(f"{self.name} redirects to {address}, use that address instead", status, fatal=True)
        if "Quota" in str(detail):
            return ImmichError(f"The storage quota of the sync user on {self.name} is full", status, fatal=True)
        if "Missing required permission" in str(detail):
            permission = str(detail).rpartition(" ")[2]
            return ImmichError(f"The API key for {self.name} lacks the permission {permission}", status, fatal=True)
        match status:
            case 401:
                return ImmichError(f"{self.name} rejected the API key", status, fatal=True)
            case 413:
                return ImmichError(f"The file is too large for the proxy in front of {self.name}", status)
            case 429:
                return ImmichError(f"{self.name} is too busy right now", status, fatal=True)
            case 502 | 503:
                return ImmichError(f"{self.name} did not answer", status, fatal=True)
            case 504:
                return ImmichError(f"{self.name} took too long to answer", status)
        reason = detail if isinstance(detail, str) and detail else f"error {status}"
        return ImmichError(f"{self.name} refused the request: {reason}", status)
