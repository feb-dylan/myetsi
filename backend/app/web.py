"""Serving the built website and the HTTP security headers (Phase 9).

With FRONTEND_DIST_DIR set, this server also serves `frontend/dist`: hashed files under
/assets are cached for a year, every other page path returns index.html (React Router
handles it) and is never cached, so a new build reaches students at once.
"""

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

# Everything the site loads comes from this server: the page, scripts, styles, the Myanmar
# font, recorded/answer audio (blob:/data:) and the API/WebSocket. No inline scripts/styles.
CONTENT_SECURITY_POLICY = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self'",
        "font-src 'self'",
        "img-src 'self' data:",
        # data: = the tiny silent WAV played inside the first tap so mobile browsers allow
        # the spoken answer to play later (useAnswerAudio unlock).
        "media-src 'self' blob: data:",
        "connect-src 'self'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    # The learning page needs the microphone; nothing needs camera or location.
    "Permissions-Policy": "microphone=(self), camera=(), geolocation=(), payment=()",
}

ASSET_CACHE = "public, max-age=31536000, immutable"
PAGE_CACHE = "no-cache"
FILE_CACHE = "public, max-age=3600"


def add_security_headers(app: FastAPI) -> None:
    @app.middleware("http")
    async def security_headers(request: Request, call_next):  # type: ignore[no-untyped-def]
        response: Response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        if request.url.path.startswith("/api/"):
            # Answers, history and account data must not be kept in shared caches.
            response.headers.setdefault("Cache-Control", "no-store")
        return response


class _AssetFiles(StaticFiles):
    """Vite names these files by content hash, so they can be cached "forever"."""

    def file_response(self, *args, **kwargs) -> Response:  # type: ignore[no-untyped-def]
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = ASSET_CACHE
        response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
        return response


def _headers(cache: str) -> dict[str, str]:
    # The CSP goes on the website's files only: FastAPI's /docs page (development) loads
    # its scripts from a CDN and would break under it.
    return {"Cache-Control": cache, "Content-Security-Policy": CONTENT_SECURITY_POLICY}


def mount_frontend(app: FastAPI, dist: Path) -> bool:
    """Serve the built website from `dist`. Returns False (and serves nothing) without a
    build, so the API still starts."""
    root = dist.resolve()
    index = root / "index.html"
    if not index.is_file():
        return False
    if (root / "assets").is_dir():
        app.mount("/assets", _AssetFiles(directory=root / "assets"), name="assets")

    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def website(path: str) -> Response:
        if path == "api" or path.startswith("api/"):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        if path:
            candidate = (root / path).resolve()
            if candidate.is_relative_to(root) and candidate.is_file():
                return FileResponse(candidate, headers=_headers(FILE_CACHE))
            if Path(path).suffix:
                # A missing file (e.g. /favicon.ico), not a page of the app.
                return Response(status_code=404)
        return FileResponse(index, headers=_headers(PAGE_CACHE))

    return True
