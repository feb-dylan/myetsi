"""The laptop launcher's pure parts (Phase 9). The real tunnel is checked by hand."""

import os
import time

import pytest

from scripts import serve

LOG = """\
2026-11-20T12:35:05Z INF Requesting new quick Tunnel on trycloudflare.com...
2026-11-20T12:35:06Z INF Calling https://api.trycloudflare.com/tunnel
2026-11-20T12:35:09Z INF |  https://carrier-humanity-seventh-subsidiaries.trycloudflare.com  |
"""


def test_tunnel_url_is_found_and_the_api_host_ignored():
    assert serve.parse_tunnel_url(LOG) == (
        "https://carrier-humanity-seventh-subsidiaries.trycloudflare.com"
    )
    assert serve.parse_tunnel_url("Calling https://api.trycloudflare.com/tunnel") is None
    assert serve.parse_tunnel_url("") is None


def test_server_listens_on_this_laptop_only_and_trusts_only_the_local_tunnel():
    command = serve.server_command(8000)
    assert command[command.index("--host") + 1] == "127.0.0.1"
    assert "--proxy-headers" in command
    assert command[command.index("--forwarded-allow-ips") + 1] == "127.0.0.1"
    assert command[command.index("--workers") + 1] == "1"
    assert "--no-access-log" in command
    assert "--reload" not in command


def test_server_env_is_production_and_light():
    env = serve.server_env(2, base={"LLM_API_KEY": "kept"})
    assert env["APP_ENV"] == "production"
    assert env["ASR_NUM_THREADS"] == env["TTS_NUM_THREADS"] == env["OMP_NUM_THREADS"] == "2"
    assert env["AUTH_COOKIE_SECURE"] == "true"
    assert env["FRONTEND_DIST_DIR"] == str(serve.DIST_DIR)
    assert env["LLM_API_KEY"] == "kept"


def test_tunnel_command_points_at_the_local_server(tmp_path):
    command = serve.tunnel_command(tmp_path / "cloudflared.exe", 8000, tmp_path / "cf.log")
    assert command[1:3] == ["tunnel", "--no-autoupdate"]
    assert command[command.index("--url") + 1] == "http://127.0.0.1:8000"


@pytest.fixture
def frontend(tmp_path):
    root = tmp_path / "frontend"
    (root / "src").mkdir(parents=True)
    (root / "src" / "main.tsx").write_text("x", encoding="utf-8")
    (root / "src" / "App.test.tsx").write_text("x", encoding="utf-8")
    (root / "index.html").write_text("x", encoding="utf-8")
    return root


def touch(path, when):
    os.utime(path, (when, when))


def test_build_needed_without_dist(frontend, tmp_path):
    assert serve.needs_build(frontend, tmp_path / "dist")


def test_build_needed_only_when_sources_changed(frontend, tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    index = dist / "index.html"
    index.write_text("built", encoding="utf-8")
    now = time.time()
    for path in frontend.rglob("*"):
        if path.is_file():
            touch(path, now - 100)
    touch(index, now - 50)
    assert not serve.needs_build(frontend, dist)
    touch(frontend / "src" / "App.test.tsx", now)  # tests do not change the build
    assert not serve.needs_build(frontend, dist)
    touch(frontend / "src" / "main.tsx", now)
    assert serve.needs_build(frontend, dist)


def test_cloudflared_missing(monkeypatch):
    monkeypatch.setattr(serve.shutil, "which", lambda name: None)
    monkeypatch.setattr(serve, "WINDOWS_CLOUDFLARED", ())
    assert serve.find_cloudflared() is None
