"""Serving the built website from the API server, and HTTP security headers (Phase 9)."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import app.main as main
from app.core.config import Settings
from app.web import CONTENT_SECURITY_POLICY, add_security_headers, mount_frontend

INDEX = '<!doctype html><html lang="my"><script type="module" src="/assets/app-1a2b.js">'


@pytest.fixture
def dist(tmp_path):
    root = tmp_path / "dist"
    (root / "assets").mkdir(parents=True)
    (root / "index.html").write_text(INDEX, encoding="utf-8")
    (root / "assets" / "app-1a2b.js").write_text("console.log(1)", encoding="utf-8")
    (root / "favicon.svg").write_text("<svg/>", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("not public", encoding="utf-8")
    return root


@pytest.fixture
def client(dist):
    app = FastAPI()

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    add_security_headers(app)
    assert mount_frontend(app, dist)
    return TestClient(app)


@pytest.mark.parametrize("path", ["/", "/learn", "/history/3f1c2b", "/settings"])
def test_pages_return_the_app_and_are_not_cached(client, path):
    response = client.get(path)
    assert response.status_code == 200
    assert response.text == INDEX
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["content-security-policy"] == CONTENT_SECURITY_POLICY


def test_hashed_assets_are_cached_for_a_year(client):
    response = client.get("/assets/app-1a2b.js")
    assert response.status_code == 200
    assert "immutable" in response.headers["cache-control"]


def test_other_files_in_dist(client):
    response = client.get("/favicon.svg")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "public, max-age=3600"


@pytest.mark.parametrize("path", ["/favicon.ico", "/assets/missing.js"])
def test_missing_files_are_404_not_the_app(client, path):
    assert client.get(path).status_code == 404


@pytest.mark.parametrize("path", ["/../secret.txt", "/%2e%2e/secret.txt", "/..%2fsecret.txt"])
def test_files_outside_dist_are_never_served(client, path):
    assert "not public" not in client.get(path).text


def test_unknown_api_paths_stay_json_404(client):
    response = client.get("/api/nothing-here")
    assert response.status_code == 404
    assert response.json() == {"detail": "Not Found"}
    assert client.get("/api/health").json() == {"status": "ok"}


def test_security_headers_everywhere(client):
    for path in ("/", "/api/health"):
        headers = client.get(path).headers
        assert headers["x-content-type-options"] == "nosniff"
        assert headers["x-frame-options"] == "DENY"
        assert headers["referrer-policy"] == "no-referrer"
        assert "microphone=(self)" in headers["permissions-policy"]


def test_api_answers_are_not_cached(client):
    assert client.get("/api/health").headers["cache-control"] == "no-store"


def test_csp_allows_only_this_server():
    assert "default-src 'self'" in CONTENT_SECURITY_POLICY
    assert "unsafe-inline" not in CONTENT_SECURITY_POLICY
    # Answer audio (blob:) and the silent WAV that unlocks audio on phones (data:); found by
    # the Phase 9 browser check through the tunnel.
    assert "media-src 'self' blob: data:" in CONTENT_SECURITY_POLICY
    assert "frame-ancestors 'none'" in CONTENT_SECURITY_POLICY


def test_without_a_build_nothing_is_mounted(tmp_path):
    assert not mount_frontend(FastAPI(), tmp_path / "missing")


def make_client(monkeypatch, **settings):
    monkeypatch.setattr(main, "get_settings", lambda: Settings(_env_file=None, **settings))
    return TestClient(main.create_app())  # no `with`: the models are not loaded


def test_production_serves_the_site_and_hides_api_docs(monkeypatch, dist):
    client = make_client(monkeypatch, app_env="production", frontend_dist_dir=dist)
    assert client.get("/docs").text == INDEX  # only a page path for React Router now
    assert client.get("/openapi.json").status_code == 404
    assert client.get("/learn").text == INDEX
    assert client.get("/api/health").json() == {"status": "ok"}


def test_development_keeps_api_docs_and_no_site(monkeypatch):
    client = make_client(monkeypatch)
    assert client.get("/openapi.json").status_code == 200
    assert client.get("/learn").status_code == 404  # the Vite dev server serves the site
