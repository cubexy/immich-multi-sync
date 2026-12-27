import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from weakref import WeakSet

import httpx
from cryptography.fernet import InvalidToken
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from immich_multi_sync import config
from immich_multi_sync.db import init_db
from immich_multi_sync.engine.manager import SyncManager
from immich_multi_sync.events import EventBus
from immich_multi_sync.immich import ImmichError
from immich_multi_sync.routes import auth, events, servers, syncs
from immich_multi_sync.routes.web import WebFiles
from immich_multi_sync.security import SecurityMiddleware, Throttle

FIELD_MESSAGES = {
    "password": "The password needs 10 to 256 characters",
    "new_password": "The new password needs 10 to 256 characters",
    "code": "The code has six digits",
    "name": "The name needs 1 to 80 characters",
    "url": "Enter the address of the server",
    "api_key": "Enter the API key",
    "interval_minutes": "The interval can be 1 minute to 7 days",
    "mirror_until": "The end date has to be in the future",
    "members": "A sync needs 2 to 20 albums",
}


async def invalid_request(request: Request, error: RequestValidationError) -> JSONResponse:
    location = error.errors()[0]["loc"]
    field = location[1] if len(location) == 2 else None
    return JSONResponse({"detail": FIELD_MESSAGES.get(field, "This request is incomplete or not valid")}, 422)


async def immich_error(request: Request, error: ImmichError) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, 424)


async def unreadable_secret(request: Request, error: InvalidToken) -> JSONResponse:
    return JSONResponse({"detail": "Saved keys cannot be read because SECRET_KEY or secret.key changed"}, 500)


async def unexpected_error(request: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": "Something went wrong. The log of this service has the details"}, 500)


async def unknown_path(path: str) -> None:
    raise HTTPException(404, "This address does not exist")


def create_app(transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = init_db()
        app.state.bus = EventBus()
        app.state.manager = SyncManager(app.state.bus, transport)
        await app.state.manager.start()
        yield
        await app.state.manager.stop()
        for connection in app.state.connections.values():
            await connection.close()
        engine.dispose()

    app = FastAPI(lifespan=lifespan, openapi_url=None, max_body_size=1024 * 1024)
    app.state.transport = transport
    app.state.throttle = Throttle()
    app.state.connections = {}
    app.state.streams = WeakSet()
    app.state.setup_secret = None
    app.state.new_totp = None
    app.add_middleware(SecurityMiddleware)
    app.add_exception_handler(RequestValidationError, invalid_request)
    app.add_exception_handler(ImmichError, immich_error)
    app.add_exception_handler(InvalidToken, unreadable_secret)
    app.add_exception_handler(Exception, unexpected_error)

    for module in (auth, servers, syncs, events):
        app.include_router(module.router)

    @app.get("/api/health", status_code=204)
    async def health() -> None: ...

    app.add_api_route("/api/{path:path}", unknown_path, methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
    if config.WEB_DIR.is_dir():
        app.mount("/", WebFiles(directory=config.WEB_DIR))
    else:
        logging.getLogger(__name__).warning("No web interface found in %s", config.WEB_DIR)
    return app
