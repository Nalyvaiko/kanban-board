"""Baseline security headers on every response - the API's JSON and the
frontend's HTML/JS/CSS alike (the backend serves both in a deploy).

Set only when a route hasn't already set its own value.
"""

from __future__ import annotations

from fastapi import FastAPI, Request

SECURITY_HEADERS = {
    # Browsers must use the declared Content-Type, not guess one (stops
    # e.g. an uploaded/user-influenced response being run as script).
    "X-Content-Type-Options": "nosniff",
    # Nobody may put the app in a frame on their own page (clickjacking).
    # The app never frames itself, so DENY rather than SAMEORIGIN.
    "X-Frame-Options": "DENY",
    # Don't leak full URLs (which contain project/task ids) to other sites.
    "Referrer-Policy": "strict-origin-when-cross-origin",
    # The app uses none of these browser features.
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
}


def install_security_headers(app: FastAPI) -> None:
    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        return response
