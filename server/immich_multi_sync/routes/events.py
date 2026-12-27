import asyncio
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.responses import StreamingResponse

from immich_multi_sync.auth import current_session, require_session
from immich_multi_sync.routes.syncs import load_syncs

PING_SECONDS = 20
CLOSED = -1

router = APIRouter()


def sync_event(manager, sync_id: int) -> str:
    syncs = load_syncs(manager, sync_id)
    if not syncs:
        return f'event: removed\ndata: {{"id": {sync_id}}}\n\n'
    return f"event: sync\ndata: {syncs[0].model_dump_json()}\n\n"


async def stream(request: Request) -> AsyncIterator[str]:
    manager = request.app.state.manager
    async with request.app.state.bus.subscribe() as queue:
        request.app.state.streams.add(queue)
        yield ": connected\n\n"
        for sync in load_syncs(manager):
            yield f"event: sync\ndata: {sync.model_dump_json()}\n\n"
        while current_session(request):
            try:
                sync_id = await asyncio.wait_for(queue.get(), PING_SECONDS)
            except TimeoutError:
                yield ": ping\n\n"
            else:
                if sync_id == CLOSED:
                    break
                yield sync_event(manager, sync_id)


def close_streams(app: FastAPI) -> None:
    for queue in app.state.streams:
        queue.put_nowait(CLOSED)


@router.get("/api/events", dependencies=[Depends(require_session)])
async def events(request: Request) -> StreamingResponse:
    headers = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}
    return StreamingResponse(stream(request), media_type="text/event-stream", headers=headers)
