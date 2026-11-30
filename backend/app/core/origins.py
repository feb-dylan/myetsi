"""Which websites may send state-changing requests and open learning sessions.

Browsers send an `Origin` header on cross-site POST/PUT/DELETE and on every WebSocket
handshake. A request is accepted when its Origin is:
- in the configured list (CORS_ORIGINS, e.g. the Vite dev server), or
- the same address as the request itself (ALLOW_SAME_ORIGIN, default on). Phase 9 serves the
  website and the API from one address (a Cloudflare quick tunnel whose name changes on every
  start), so the address cannot be configured in advance. The tunnel keeps the browser's
  `Host` header, and a browser on another website cannot make `Origin` equal our host, so
  this still blocks cross-site request forgery and cross-site WebSocket hijacking.

Requests without Origin (curl, tests, server-to-server) are not from a browser page and are
allowed; they cannot carry a student's login cookie on another site's behalf.
"""

from urllib.parse import urlsplit


def origin_allowed(
    origin: str | None, host: str | None, *, allowed: list[str], allow_same_origin: bool
) -> bool:
    if origin is None:
        return True
    if origin in allowed:
        return True
    if not allow_same_origin or not host:
        return False
    try:
        parts = urlsplit(origin)
    except ValueError:
        return False
    # "null" (sandboxed iframes, file://) has no host and never matches.
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return False
    return parts.netloc.lower() == host.strip().lower()
