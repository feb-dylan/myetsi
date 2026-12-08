"""Run MyETSI for students from this laptop (Phase 9): one address for the website and API.

    python -m scripts.serve              # website + API + public HTTPS address (Cloudflare)
    python -m scripts.serve --local      # only on this laptop: http://127.0.0.1:8000
    python -m scripts.serve --build      # rebuild the website first (also automatic when
                                         #   frontend files changed since the last build)
    python -m scripts.serve --threads 1  # even lighter on the CPU (default 2)

What it does:
1. Builds frontend/dist if it is missing or older than the frontend sources.
2. Backs up the SQLite database (scripts.backup_db, newest 14 kept).
3. Starts the server on 127.0.0.1 only (nothing else on the network can reach it directly):
   production mode, light settings (2 CPU threads for the speech models, no access log),
   client IPs taken from the tunnel's X-Forwarded-For so per-student limits still work.
4. Starts a Cloudflare quick tunnel (free, no account): an https://....trycloudflare.com
   address that works on phones (the microphone needs HTTPS). The address changes on every
   start. Waits until it answers, then prints it.
5. Keeps Windows from sleeping while it runs. Ctrl+C stops everything.

Needs: `cloudflared` (winget install --id Cloudflare.cloudflared), npm for building, models
(python -m scripts.download_models) and LLM_API_KEY in .env. See docs/DEPLOYMENT.md.
"""

import argparse
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterable
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from app.core.config import BACKEND_DIR, Settings
from scripts import backup_db

FRONTEND_DIR = BACKEND_DIR.parent / "frontend"
DIST_DIR = FRONTEND_DIR / "dist"
DEFAULT_PORT = 8000
DEFAULT_THREADS = 2
# Frontend inputs that change the build (node_modules and test files are ignored).
BUILD_INPUTS = ("src", "public", "index.html", "package.json", "vite.config.ts")
# The tunnel's own address. cloudflared also logs api.trycloudflare.com (where it asks
# for a tunnel), which is not ours: quick-tunnel names always contain hyphens.
TUNNEL_URL = re.compile(r"https://(?!api\.)[a-z0-9]+(?:-[a-z0-9]+)+\.trycloudflare\.com")
WINDOWS_CLOUDFLARED = (
    Path(r"C:\Program Files (x86)\cloudflared\cloudflared.exe"),
    Path(r"C:\Program Files\cloudflared\cloudflared.exe"),
)


class ServeError(Exception):
    """A step failed; the message says what to do."""


# --- Website build ------------------------------------------------------------------------


def _files(paths: Iterable[Path]) -> Iterable[Path]:
    for path in paths:
        if path.is_file():
            yield path
        elif path.is_dir():
            yield from (p for p in path.rglob("*") if p.is_file() and ".test." not in p.name)


def needs_build(frontend_dir: Path = FRONTEND_DIR, dist_dir: Path = DIST_DIR) -> bool:
    index = dist_dir / "index.html"
    if not index.is_file():
        return True
    built = index.stat().st_mtime
    inputs = _files(frontend_dir / name for name in BUILD_INPUTS)
    return any(path.stat().st_mtime > built for path in inputs)


def build_frontend(frontend_dir: Path = FRONTEND_DIR) -> None:
    npm = shutil.which("npm")
    if npm is None:
        raise ServeError("npm was not found. Install Node.js, then run `npm install` in frontend/.")
    print("Building the website (npm run build)...", flush=True)
    result = subprocess.run([npm, "run", "build"], cwd=frontend_dir)
    if result.returncode != 0:
        raise ServeError("The website build failed (see the messages above).")


# --- Server -------------------------------------------------------------------------------


def server_command(port: int) -> list[str]:
    return [
        sys.executable,
        "-m",
        "uvicorn",
        "app.main:app",
        "--host",
        "127.0.0.1",  # only this laptop; students come through the tunnel
        "--port",
        str(port),
        "--workers",
        "1",  # rate limits and sessions live in this one process
        "--proxy-headers",
        "--forwarded-allow-ips",
        "127.0.0.1",  # trust X-Forwarded-For only from cloudflared on this laptop
        "--no-access-log",  # privacy and less work: the app logs numbers only
        "--timeout-graceful-shutdown",
        "5",
    ]


def server_env(threads: int, base: dict[str, str] | None = None) -> dict[str, str]:
    env = dict(os.environ if base is None else base)
    env.update(
        {
            "APP_ENV": "production",
            "FRONTEND_DIST_DIR": str(DIST_DIR),
            "ALLOW_SAME_ORIGIN": "true",
            "AUTH_COOKIE_SECURE": "true",
            "ASR_NUM_THREADS": str(threads),
            "TTS_NUM_THREADS": str(threads),
            # Also caps the e5 embedder and any library thread pools (read at import).
            "OMP_NUM_THREADS": str(threads),
            "MKL_NUM_THREADS": str(threads),
            "PYTHONUTF8": "1",
        }
    )
    return env


def wait_for_health(base_url: str, process: subprocess.Popen, timeout: float = 600) -> None:
    """Wait until /api/health answers (loading the models takes a minute or two)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise ServeError("The server stopped while starting (see the messages above).")
        try:
            if httpx.get(f"{base_url}/api/health", timeout=3).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(1)
    raise ServeError(f"The server did not start within {timeout:.0f} seconds.")


# --- Tunnel -------------------------------------------------------------------------------


def find_cloudflared() -> Path | None:
    found = shutil.which("cloudflared")
    if found:
        return Path(found)
    if sys.platform == "win32":
        return next((path for path in WINDOWS_CLOUDFLARED if path.is_file()), None)
    return None


def tunnel_command(cloudflared: Path, port: int, logfile: Path) -> list[str]:
    return [
        str(cloudflared),
        "tunnel",
        "--no-autoupdate",
        "--url",
        f"http://127.0.0.1:{port}",
        # Some networks block UDP/QUIC (port 7844); HTTP/2 connects everywhere TCP works.
        "--protocol",
        "http2",
        "--logfile",
        str(logfile),
    ]


def parse_tunnel_url(text: str) -> str | None:
    match = TUNNEL_URL.search(text)
    return match.group(0) if match else None


def wait_for_tunnel_url(logfile: Path, process: subprocess.Popen, timeout: float = 90) -> str:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise ServeError("cloudflared stopped. Check the internet connection and try again.")
        if logfile.is_file():
            url = parse_tunnel_url(logfile.read_text(encoding="utf-8", errors="replace"))
            if url:
                return url
        time.sleep(1)
    raise ServeError("Cloudflare did not give an address in time. Try again in a minute.")


def wait_until_public(url: str, timeout: float = 120) -> bool:
    """A new address needs a few seconds before DNS knows it. True once it answers."""
    host = urlsplit(url).hostname or ""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            socket.getaddrinfo(host, 443)
            if httpx.get(f"{url}/api/health", timeout=10).status_code == 200:
                return True
        except (OSError, httpx.HTTPError):
            pass
        time.sleep(3)
    return False


# --- Keep the laptop awake (Windows) -----------------------------------------------------

_ES_CONTINUOUS = 0x80000000
_ES_SYSTEM_REQUIRED = 0x00000001


def keep_awake(on: bool) -> None:
    """Stop Windows from sleeping while serving (the screen may still turn off)."""
    if sys.platform != "win32":
        return
    import ctypes

    flags = _ES_CONTINUOUS | (_ES_SYSTEM_REQUIRED if on else 0)
    ctypes.windll.kernel32.SetThreadExecutionState(flags)


# --- Main ---------------------------------------------------------------------------------


def stop(process: subprocess.Popen | None) -> None:
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()


def preflight(settings: Settings) -> None:
    """Warn (do not stop) when a feature will be off."""
    if settings.llm_provider != "none" and settings.llm_api_key is None:
        print("WARNING: LLM_API_KEY is not set in backend/.env: the AI tutor will be off.")
    missing = [
        name
        for name, path, engine in (
            ("speech recognition", settings.asr_model_path, settings.asr_engine),
            ("speech (MyanmarTTS)", settings.tts_model_path, settings.tts_engine),
            ("textbook search", settings.embedding_model_path, settings.embedding_engine),
        )
        if engine != "none" and not path.is_dir()
    ]
    if missing:
        print(f"WARNING: models missing for {', '.join(missing)}: run scripts.download_models.")


def run(args: argparse.Namespace) -> int:
    settings = Settings()
    preflight(settings)

    if args.build or needs_build():
        build_frontend()

    if not args.no_backup:
        source = backup_db.database_file(settings)
        if source is not None and source.is_file():
            print(f"Database backed up to {backup_db.backup(source)}")

    cloudflared = None
    if not args.local:
        cloudflared = find_cloudflared()
        if cloudflared is None:
            raise ServeError(
                "cloudflared was not found. Install it with:\n"
                "  winget install --id Cloudflare.cloudflared\n"
                "or run with --local (this laptop only)."
            )

    local_url = f"http://127.0.0.1:{args.port}"
    server = tunnel = None
    keep_awake(True)
    try:
        print(f"Starting the server with {args.threads} CPU thread(s); loading models...")
        server = subprocess.Popen(
            server_command(args.port), cwd=BACKEND_DIR, env=server_env(args.threads)
        )
        wait_for_health(local_url, server)

        public_url = None
        if cloudflared is not None:
            logfile = Path(tempfile.gettempdir()) / "myetsi-cloudflared.log"
            logfile.unlink(missing_ok=True)
            print("Opening the public HTTPS address (Cloudflare quick tunnel)...")
            tunnel = subprocess.Popen(
                tunnel_command(cloudflared, args.port, logfile),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            public_url = wait_for_tunnel_url(logfile, tunnel)
            if not wait_until_public(public_url):
                print("WARNING: the address does not answer yet; it may take another minute.")

        line = "=" * 64
        print(f"\n{line}\nMyETSI is running.")
        if public_url:
            print(f"  Students open:  {public_url}")
            print("  (a new address every start: share it again each time)")
        print(f"  On this laptop: {local_url}")
        print(f"Keep this window open and the laptop on. Ctrl+C stops MyETSI.\n{line}\n")

        while True:
            if server.poll() is not None:
                raise ServeError("The server stopped unexpectedly (see the messages above).")
            if tunnel is not None and tunnel.poll() is not None:
                raise ServeError("The Cloudflare tunnel closed. Start again for a new address.")
            time.sleep(2)
    except KeyboardInterrupt:
        print("\nStopping MyETSI...")
        return 0
    finally:
        stop(tunnel)
        stop(server)
        keep_awake(False)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run MyETSI for students from this laptop.")
    parser.add_argument("--local", action="store_true", help="no public address")
    parser.add_argument("--build", action="store_true", help="rebuild the website first")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument(
        "--threads", type=int, default=DEFAULT_THREADS, help="CPU threads for the models"
    )
    parser.add_argument("--no-backup", action="store_true", help="skip the database backup")
    args = parser.parse_args()
    if args.threads < 1:
        parser.error("--threads must be at least 1")
    try:
        return run(args)
    except ServeError as exc:
        print(f"\nERROR: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
