"""Local accounts and revocable, opaque browser sessions."""
import hashlib
import hmac
import os
import secrets
import time
from collections import deque
from threading import Lock
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import Field, SecretStr, field_validator
from sqlalchemy import Column, ForeignKey, Integer, String, Table, delete, insert, select, update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError

from app.schemas import Contract
from app.store import metadata, sessions, token_hash

router = APIRouter(prefix="/api/auth")
COOKIE = "vaani_account"
LIFETIME = 7 * 86400
accounts = Table("accounts", metadata,
    Column("id", ForeignKey("sessions.id"), primary_key=True),
    Column("email", String(254), unique=True, nullable=False),
    Column("name", String(70), nullable=False),
    Column("password_hash", String, nullable=False))
logins = Table("account_logins", metadata,
    Column("token", String(64), primary_key=True),
    Column("owner", ForeignKey("accounts.id"), nullable=False),
    Column("expires", Integer, nullable=False))


preferences = Table("account_preferences", metadata,
    Column("owner", ForeignKey("accounts.id"), primary_key=True),
    Column("pace", String(10), nullable=False))


class Profile(Contract):
    name: str = Field(min_length=1, max_length=70, pattern=r"\S")
    pace: Literal["standard", "slow", "slower"]


class Credentials(Contract):
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password: SecretStr = Field(min_length=1, max_length=256)

    @field_validator("email", mode="before")
    @classmethod
    def normalize(cls, value):
        return value.strip().casefold() if isinstance(value, str) else value


class Registration(Credentials):
    name: str = Field(min_length=1, max_length=70, pattern=r"\S")
    password: SecretStr = Field(min_length=10, max_length=256)


class AttemptLimit:
    """Bound password hashing work per network peer in this local server."""
    def __init__(self):
        self.events = {}
        self.lock = Lock()

    def check(self, peer):
        now = time.monotonic()
        with self.lock:
            self.events = {k:v for k,v in self.events.items() if v and v[-1] > now - 600}
            attempts = self.events.setdefault(peer, deque())
            while attempts and attempts[0] <= now - 600:
                attempts.popleft()
            if len(attempts) >= 30:
                raise HTTPException(429, "Too many attempts. Try again in ten minutes.")
            attempts.append(now)


def derive(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1,
                          maxmem=64*1024*1024, dklen=32).hex()


def begin_session(conn, owner_id, request, response):
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    previous = request.cookies.get(COOKIE, "")
    conn.execute(delete(logins).where((logins.c.expires <= now) | (logins.c.token == token_hash(previous))))
    conn.execute(insert(logins).values(token=token_hash(token), owner=owner_id, expires=now + LIFETIME))
    response.set_cookie(COOKIE, token, max_age=LIFETIME, httponly=True, path="/api",
                        secure=os.getenv("CM_SECURE_COOKIE") == "1", samesite="strict")


def public_account(row):
    return {"name": row["name"], "email": row["email"], "pace": row.get("pace") or "standard"}


@router.post("/register", status_code=201)
def register(payload: Registration, request: Request, response: Response):
    request.app.state.auth_limit.check(request.client.host)
    salt = secrets.token_bytes(16)
    encoded = salt.hex() + "." + derive(payload.password.get_secret_value(), salt)
    account = {"name": payload.name.strip(), "email": payload.email}
    owner_id = secrets.token_hex(32)
    try:
        with request.app.state.store.engine.begin() as conn:
            conn.execute(insert(sessions).values(id=owner_id))
            conn.execute(insert(accounts).values(id=owner_id, password_hash=encoded, **account))
            begin_session(conn, owner_id, request, response)
    except IntegrityError:
        raise HTTPException(409, "An account with this email already exists. Sign in to continue.") from None
    return public_account(account)


@router.post("/login")
def login(payload: Credentials, request: Request, response: Response):
    request.app.state.auth_limit.check(request.client.host)
    with request.app.state.store.engine.connect() as conn:
        row = conn.execute(select(accounts, preferences.c.pace).outerjoin(preferences)
                           .where(accounts.c.email == payload.email)).mappings().first()
    salt, expected = row["password_hash"].split(".") if row else ("00"*16, "00"*32)
    valid = hmac.compare_digest(derive(payload.password.get_secret_value(), bytes.fromhex(salt)), expected)
    if not row or not valid:
        raise HTTPException(401, "The email or password is incorrect.")
    with request.app.state.store.engine.begin() as conn:
        begin_session(conn, row["id"], request, response)
    return public_account(row)


def current_account(request: Request):
    token = request.cookies.get(COOKIE)
    if not token or len(token) != 43:
        return None
    with request.app.state.store.engine.connect() as conn:
        return conn.execute(select(accounts.c.id, accounts.c.email, accounts.c.name, preferences.c.pace)
            .outerjoin(preferences, accounts.c.id == preferences.c.owner)
            .join(logins, accounts.c.id == logins.c.owner)
            .where(logins.c.token == token_hash(token), logins.c.expires > int(time.time()))).mappings().first()


def owner(account=Depends(current_account)):
    if account is None:
        raise HTTPException(401, "Please sign in to access your workspace.")
    return account["id"]


@router.get("/me")
def me(account=Depends(current_account)):
    return public_account(account) if account else None


@router.post("/profile")
def save_profile(payload: Profile, request: Request, identity: str = Depends(owner)):
    with request.app.state.store.engine.begin() as conn:
        conn.execute(update(accounts).where(accounts.c.id == identity).values(name=payload.name.strip()))
        conn.execute(sqlite_insert(preferences).values(owner=identity, pace=payload.pace)
                     .on_conflict_do_update(index_elements=["owner"], set_={"pace":payload.pace}))
        row = conn.execute(select(accounts.c.name, accounts.c.email, preferences.c.pace)
            .join(preferences).where(accounts.c.id == identity)).mappings().one()
    return public_account(row)


@router.post("/logout")
def logout(request: Request, response: Response):
    with request.app.state.store.engine.begin() as conn:
        conn.execute(delete(logins).where(logins.c.token == token_hash(request.cookies.get(COOKIE, ""))))
    response.delete_cookie(COOKIE, path="/api")
    return {"signed_out": True}

