from pathlib import Path

from fastapi.responses import HTMLResponse
from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

from immich_multi_sync.security import page_policy


class WebFiles(StaticFiles):
    """The React build, where every unknown path is a page of the app."""

    def page(self) -> HTMLResponse:
        html = (Path(self.directory) / "index.html").read_text()
        return HTMLResponse(html, headers={"Cache-Control": "no-cache", "Content-Security-Policy": page_policy(html)})

    async def get_response(self, path: str, scope: Scope) -> Response:
        if path == "index.html":
            return self.page()
        hashed = path.startswith("assets/")
        try:
            response = await super().get_response(path, scope)
        except HTTPException as error:
            if error.status_code != 404 or hashed:
                raise
            return self.page()
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable" if hashed else "no-cache"
        return response
