"""Password hashing, bearer tokens, and the auth/role dependencies routers
use to guard endpoints.

Passwords are hashed with PBKDF2-HMAC-SHA256 (stdlib `hashlib`, no extra
dependency) and salted per-user. Sessions are opaque bearer tokens, handed
to the client by `/auth/register`, `/auth/login`, and `/auth/google`, and
sent back as `Authorization: Bearer <token>`.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .errors import forbidden, unauthorized
from .models import ProjectMember, Role, User
from .store import Store, store
from .telemetry import active_sessions

_PBKDF2_ITERATIONS = 200_000

# auto_error=False so routes that allow anonymous access (e.g. GET /auth/me)
# can inspect "no credentials" themselves instead of getting a 403 from
# FastAPI's security layer before the handler even runs.
_bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), _PBKDF2_ITERATIONS)
    return f"{salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt, hex_digest = stored.split("$", 1)
    except ValueError:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), _PBKDF2_ITERATIONS)
    return hmac.compare_digest(digest.hex(), hex_digest)


# A real hash of a random password nobody knows. Login verifies against it
# when there is no stored hash to check (unknown email, or a Google-only
# account), so a failed login costs the same PBKDF2 work either way and
# response time doesn't reveal which emails have accounts.
_DUMMY_HASH = hash_password(secrets.token_hex(16))


def verify_password_or_dummy(password: str, stored: str | None) -> bool:
    """`verify_password`, but always does the hashing work - against a dummy
    hash when `stored` is None - and returns False in that case."""
    if stored is None:
        verify_password(password, _DUMMY_HASH)
        return False
    return verify_password(password, stored)


# Session tokens are stored only as a SHA-256 hash, so a copy of the
# database (a backup, a leaked SQLite file, someone with DB access) can't be
# used to take over sessions - the client holds the only copy of the token
# itself. A plain, unsalted hash is enough here: the token is 256 bits of
# randomness, so there's nothing to brute-force or look up.
def token_key(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def issue_token(user_id: str, db: Store = store) -> str:
    token = secrets.token_urlsafe(32)
    db.tokens[token_key(token)] = user_id
    active_sessions.add(1)
    return token


def revoke_token(token: str, db: Store = store) -> None:
    """End a session, given its token - or the key it's stored under
    (e.g. from listing a user's sessions), or a session stored the old,
    unhashed way."""
    removed = db.tokens.pop(token_key(token), None) or db.tokens.pop(token, None)
    if removed is not None:
        active_sessions.add(-1)


def _user_from_credentials(
    credentials: HTTPAuthorizationCredentials | None, db: Store
) -> User | None:
    if credentials is None:
        return None
    token = credentials.credentials
    key = token_key(token)
    user_id = db.tokens.get(key)
    if user_id is None:
        # Issued before tokens were hashed: still valid, and moved to the
        # hashed form now, so nobody is signed out by the upgrade and the
        # plaintext copy doesn't stay in the database.
        user_id = db.tokens.pop(token, None)
        if user_id is None:
            return None
        db.tokens[key] = user_id
    return db.users.get(user_id)


def get_current_user_optional(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> User | None:
    return _user_from_credentials(credentials, store)


def get_token_optional(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> str | None:
    return credentials.credentials if credentials else None


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> User:
    user = _user_from_credentials(credentials, store)
    if user is None:
        raise unauthorized("Sign in required")
    return user


# ---------------------------------------------------------------------------
# Project-role helpers
# ---------------------------------------------------------------------------


def require_member(project_id: str, user: User, db: Store = store) -> ProjectMember:
    """Raise 403 unless `user` belongs to `project_id`; otherwise return the membership."""
    member = db.get_member(project_id, user.id)
    if member is None:
        raise forbidden("You are not a member of this project")
    return member


def require_role(project_id: str, user: User, roles: set[Role], db: Store = store) -> ProjectMember:
    """Raise 403 unless `user`'s role on `project_id` is one of `roles`."""
    member = require_member(project_id, user, db)
    if member.role not in roles:
        raise forbidden("You do not have permission to perform this action")
    return member


def require_admin(project_id: str, user: User, db: Store = store) -> ProjectMember:
    return require_role(project_id, user, {Role.admin}, db)


def require_contributor(project_id: str, user: User, db: Store = store) -> ProjectMember:
    """member or admin - i.e. anyone but a viewer."""
    return require_role(project_id, user, {Role.admin, Role.member}, db)
