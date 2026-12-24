"""Accounts and sessions: replaces the old PHP login.

Passwords are stored as Argon2 hashes. Sessions are random tokens kept in an
HttpOnly cookie, and only a hash of each token is stored, so a leaked database
can't be used to sign in.
"""
import hashlib
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr, Field

from backend.config import settings
from backend.db import connect, get_db

SESSION_COOKIE = "curai_session"
SESSION_LIFETIME = timedelta(days=14)
STAFF_SESSION_LIFETIME = timedelta(hours=12)  # staff accounts reach many patients' records
BAD_LOGIN = "Incorrect email or password."
MAX_FAILED_LOGINS = 10
FAILED_LOGIN_WINDOW = timedelta(minutes=15)

# A session's last use is rewritten no more often than this, to keep reads from becoming writes.
TOUCH_EVERY = timedelta(minutes=1)
# Sent by the pages on their own timed refreshes, which are not a person using the app.
BACKGROUND_HEADER = "X-Curai-Background"

router = APIRouter(prefix="/api")
hasher = PasswordHasher()
# Checked when an email isn't found, so unknown emails take as long as wrong passwords.
DUMMY_HASH = hasher.hash(secrets.token_urlsafe(16))


class Registration(BaseModel):
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    role: Literal["doctor", "patient"]


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _public_user(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "first_name": row["first_name"],
        "last_name": row["last_name"],
        "email": row["email"],
        "role": row["role"],
        "account_status": row["account_status"],
    }


def _start_session(db: sqlite3.Connection, response: Response, user_id: int, role: str) -> None:
    token = secrets.token_urlsafe(32)
    lifetime = STAFF_SESSION_LIFETIME if role == "doctor" else SESSION_LIFETIME
    db.execute("DELETE FROM sessions WHERE expires_at <= ?", (_now().isoformat(),))
    db.execute(
        "INSERT INTO sessions (token_hash, user_id, expires_at, last_seen_at) VALUES (?, ?, ?, ?)",
        (_hash_token(token), user_id, (_now() + lifetime).isoformat(), _now().isoformat()),
    )
    # Committed here, not by get_db: a dependency's exit runs after the response has gone out, so on a
    # slow host the browser's next request could arrive before the session exists and be refused.
    db.commit()
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(lifetime.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )


# Judge mode's demo door (backend/judge.py) starts sessions through exactly this code.
start_session = _start_session
hash_token = _hash_token


def current_user(
    request: Request,
    curai_session: Optional[str] = Cookie(default=None),
    db: sqlite3.Connection = Depends(get_db),
) -> Optional[sqlite3.Row]:
    if not curai_session:
        return None
    token_hash = _hash_token(curai_session)
    now = _now()
    row = db.execute(
        """
        SELECT users.*, sessions.last_seen_at AS session_last_seen FROM sessions
        JOIN users ON users.id = sessions.user_id
        WHERE sessions.token_hash = ? AND sessions.expires_at > ?
          AND users.account_status != 'suspended'
        """,
        (token_hash, now.isoformat()),
    ).fetchone()
    if row is None:
        return None
    idle = timedelta(minutes=settings.session_idle_minutes)
    seen = datetime.fromisoformat(row["session_last_seen"]) if row["session_last_seen"] else None
    if idle and seen is not None and now - seen > idle:
        # Left idle too long. The session is removed, so it can't be picked up again later.
        db.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
        db.commit()
        return None
    # Activity slides the limit. A page's own background polling (it says so in a header) doesn't,
    # or an unattended screen would stay signed in for ever. Written at most once a minute, and
    # committed at once so this request holds no write lock because of it.
    background = request.headers.get(BACKGROUND_HEADER) == "1"
    if not background and (seen is None or now - seen >= TOUCH_EVERY):
        db.execute("UPDATE sessions SET last_seen_at = ? WHERE token_hash = ?", (now.isoformat(), token_hash))
        db.commit()
    return row


def require_user(user: Optional[sqlite3.Row] = Depends(current_user)) -> sqlite3.Row:
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Please sign in.")
    return user


def require_staff_account(user: sqlite3.Row = Depends(require_user)) -> sqlite3.Row:
    """A staff sign-in that may not be verified yet: for onboarding steps only."""
    if user["role"] != "doctor":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This is for staff accounts.")
    return user


def require_doctor(user: sqlite3.Row = Depends(require_user)) -> sqlite3.Row:
    """Verified clinical staff only. A registered account isn't enough."""
    if user["role"] != "doctor":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This tool is for doctors.")
    if user["account_status"] != "verified":
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            {"code": "staff_not_verified", "message": "An organization administrator must verify this account first."},
        )
    return user


def _email_key(email: str) -> str:
    return hashlib.sha256(email.encode()).hexdigest()


def _too_many_failures(db: sqlite3.Connection, email: str) -> bool:
    since = (_now() - FAILED_LOGIN_WINDOW).isoformat()
    count = db.execute(
        "SELECT COUNT(*) FROM login_failures WHERE email_hash = ? AND failed_at > ?", (_email_key(email), since)
    ).fetchone()[0]
    return count >= MAX_FAILED_LOGINS


def _remember_failure(email: str) -> None:
    """Uses its own connection, because the request's work is rolled back on a refusal."""
    connection = connect()
    try:
        connection.execute("DELETE FROM login_failures WHERE failed_at <= ?", ((_now() - FAILED_LOGIN_WINDOW).isoformat(),))
        connection.execute(
            "INSERT INTO login_failures (email_hash, failed_at) VALUES (?, ?)", (_email_key(email), _now().isoformat())
        )
        connection.commit()
    finally:
        connection.close()


def _per_address(rule_name: str):
    """ratelimit imports this module, so it is imported here, when a request arrives."""

    def check(request: Request) -> None:
        from backend import ratelimit

        ratelimit.per_client(rule_name)(request)

    return check


@router.post("/auth/register", status_code=status.HTTP_201_CREATED, dependencies=[Depends(_per_address("register_per_address"))])
def register(
    details: Registration, response: Response, db: sqlite3.Connection = Depends(get_db)
) -> dict:
    try:
        cursor = db.execute(
            """
            INSERT INTO users (first_name, last_name, email, password_hash, role, account_status)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                details.first_name.strip(),
                details.last_name.strip(),
                details.email.lower(),
                hasher.hash(details.password),
                details.role,
                # A self-declared doctor is unverified until an administrator says otherwise.
                "active" if details.role == "patient" else "pending_verification",
            ),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "An account with this email already exists."
        ) from None
    _start_session(db, response, cursor.lastrowid, details.role)
    row = db.execute("SELECT * FROM users WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return _public_user(row)


@router.post("/auth/login", dependencies=[Depends(_per_address("login_per_address"))])
def login(
    credentials: Credentials, response: Response, db: sqlite3.Connection = Depends(get_db)
) -> dict:
    email = credentials.email.lower()
    if _too_many_failures(db, email):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many attempts. Please try again in 15 minutes.")
    row = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    try:
        hasher.verify(row["password_hash"] if row else DUMMY_HASH, credentials.password)
    except (VerificationError, InvalidHashError):
        _remember_failure(email)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, BAD_LOGIN) from None
    if row is None:
        _remember_failure(email)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, BAD_LOGIN)
    if row["account_status"] == "suspended":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account is suspended.")
    db.execute("DELETE FROM login_failures WHERE email_hash = ?", (_email_key(email),))
    _start_session(db, response, row["id"], row["role"])
    return _public_user(row)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    curai_session: Optional[str] = Cookie(default=None),
    db: sqlite3.Connection = Depends(get_db),
) -> None:
    if curai_session:
        db.execute("DELETE FROM sessions WHERE token_hash = ?", (_hash_token(curai_session),))
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/me")
def me(user: sqlite3.Row = Depends(require_user)) -> dict:
    return _public_user(user)


@router.get("/auth/session")
def session_status(user: Optional[sqlite3.Row] = Depends(current_user)) -> dict[str, bool]:
    """Let a guest choose the sign-in screen without requesting a protected profile."""
    return {"authenticated": user is not None}
