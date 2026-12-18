"""FastAPI application entrypoint.

Run with: `uv run uvicorn kanban_backend.main:app --reload`
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .db import SessionLocal, end_session_scope, init_db, new_session_scope
from .errors import install_error_handlers, not_found
from .routers import (
    activity,
    attachments,
    auth,
    boards,
    comments,
    dashboard,
    health,
    labels,
    members,
    projects,
    relations,
    tasks,
    users,
)
from .security_headers import install_security_headers
from .seed import lock_private_demo_accounts, seed_demo_data
from .store import store
from .telemetry import setup_telemetry

# Populated by the Docker build (see ../../Dockerfile), which copies the
# frontend's static build output here. Absent in local dev, where the
# frontend is served separately by `npm run dev` (see README).
FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "static"

ALL_ROUTERS = (
    health.router,
    auth.router,
    users.router,
    projects.router,
    members.router,
    boards.router,
    tasks.router,
    comments.router,
    attachments.router,
    labels.router,
    relations.router,
    activity.router,
    dashboard.router,
)


def create_app() -> FastAPI:
    app = FastAPI(title="Mini Jira API", version="1.0.0")
    # The JS bundle, index.html and large JSON lists (board data, task
    # lists, activity) compress several-fold. Below 1 KB it isn't worth
    # the CPU, and clients that don't send Accept-Encoding: gzip get the
    # plain response as before.
    #
    # Added first on purpose, so it's the innermost middleware: it then
    # sees each route's own response, with its Content-Length. An
    # @app.middleware("http") layer inside it would hand it a streamed
    # body of unknown size instead, and every response - even a 50-byte
    # one - would get gzipped and lose its Content-Length.
    app.add_middleware(GZipMiddleware, minimum_size=1000)

    install_error_handlers(app)
    install_security_headers(app)

    setup_telemetry(app)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def db_session_middleware(request: Request, call_next):
        # Gives this request its own session scope (see db.py - route
        # handlers and their dependencies can run on different worker
        # threads, so this can't just be "the current thread's session"),
        # commits whatever it accumulated only if the request succeeded,
        # and always tears it down afterward.
        #
        # "Succeeded" means a < 400 response, not just "no unhandled
        # exception": an ApiError raised mid-handler becomes a normal 4xx
        # response by the time it gets here, so committing on that would
        # persist whatever the handler had already written before it
        # failed - a half-applied request. A request is all or nothing.
        token = new_session_scope()
        try:
            response = await call_next(request)
            if response.status_code < 400:
                SessionLocal.commit()
            else:
                SessionLocal.rollback()
            return response
        except Exception:
            SessionLocal.rollback()
            raise
        finally:
            end_session_scope(token)

    for router in ALL_ROUTERS:
        app.include_router(router, prefix="/api")

    if FRONTEND_DIR.is_dir():
        mount_frontend(app, FRONTEND_DIR)

    return app


# Vite puts a content hash in every file name under assets/, so a given
# URL's content never changes - browsers can keep it for good. The HTML
# shell (index.html) is the opposite: it's what points at the current
# hashes, so it must be revalidated every time or a deploy wouldn't reach
# returning visitors.
IMMUTABLE_CACHE = "public, max-age=31536000, immutable"
REVALIDATE = "no-cache"


class _HashedAssets(StaticFiles):
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        if response.status_code == 200:
            response.headers["Cache-Control"] = IMMUTABLE_CACHE
        return response


def mount_frontend(app: FastAPI, frontend_dir: Path) -> None:
    app.mount("/assets", _HashedAssets(directory=frontend_dir / "assets"), name="frontend-assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_frontend(full_path: str) -> FileResponse:
        # This catches literally any unmatched path, including ones
        # under /api/ - without this check, a typo'd or removed API
        # endpoint would silently return the HTML app shell (200)
        # instead of a real 404.
        if full_path.startswith("api/"):
            raise not_found()
        # Any real static file (favicon.ico, robots.txt, ...) is served
        # as-is; everything else - including client-side routes like
        # /projects/abc/board, which aren't real files - falls back to
        # the app shell so TanStack Router can take over.
        candidate = (frontend_dir / full_path).resolve()
        if full_path and frontend_dir in candidate.parents and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(frontend_dir / "index.html", headers={"Cache-Control": REVALIDATE})


app = create_app()

init_db()

# Seeded once, at import time, so the API has demo data as soon as the
# process starts - no separate setup step required. Tests reset the store
# between cases (see tests/conftest.py) rather than relying on this data.
# Only seeds an empty database, so restarting the server (or pointing it at
# an already-seeded DB) doesn't recreate the demo accounts/projects.
if not store.users.any():
    seed_demo_data(store)
    SessionLocal.commit()
# Databases seeded before the private demo accounts got their own password
# still accept the published one for them - fix that once, at startup.
if lock_private_demo_accounts(store):
    SessionLocal.commit()
SessionLocal.remove()
