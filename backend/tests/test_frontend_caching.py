"""Cache headers on the built frontend the backend serves in a deploy.

Uses a throwaway frontend directory mounted on a bare app, so it doesn't
depend on a real `npm run build` having happened.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kanban_backend.main import IMMUTABLE_CACHE, REVALIDATE, mount_frontend


@pytest.fixture()
def frontend(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "index-3f9a1c.js").write_text("console.log('app')")
    (tmp_path / "index.html").write_text("<!doctype html><title>app</title>")
    (tmp_path / "favicon.ico").write_bytes(b"\x00\x00")
    app = FastAPI()
    mount_frontend(app, tmp_path.resolve())
    return TestClient(app)


def test_hashed_assets_are_cached_for_good(frontend):
    response = frontend.get("/assets/index-3f9a1c.js")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == IMMUTABLE_CACHE


def test_missing_asset_is_not_cached(frontend):
    response = frontend.get("/assets/index-old.js")
    assert response.status_code == 404
    assert response.headers.get("Cache-Control") != IMMUTABLE_CACHE


@pytest.mark.parametrize("path", ["/", "/projects/abc/board"])
def test_app_shell_is_always_revalidated(frontend, path):
    response = frontend.get(path)
    assert response.status_code == 200
    assert "<title>app</title>" in response.text
    assert response.headers["Cache-Control"] == REVALIDATE


def test_other_static_files_and_api_404s_are_unchanged(frontend):
    favicon = frontend.get("/favicon.ico")
    assert favicon.status_code == 200
    assert "Cache-Control" not in favicon.headers
    assert frontend.get("/api/nope").status_code == 404
