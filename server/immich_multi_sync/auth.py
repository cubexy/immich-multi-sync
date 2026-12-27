import asyncio
import hashlib
import io
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pyotp
import segno
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import HTTPException, Request, Response
from sqlalchemy import delete, select

from immich_multi_sync.crypto import decrypt
from immich_multi_sync.db import new_session, now
from immich_multi_sync.models import Admin, LoginSession
from immich_multi_sync.schemas import LoginIn, TotpStartOut
from immich_multi_sync.security import client_address

COOKIE = "immich_multi_sync_session"
COOKIE_AGE = timedelta(days=400)  # browser maximum
SESSION_AGE = timedelta(days=30)
WRONG_LOGIN = "The password or the code is not right. Every code works only once"

hasher = PasswordHasher()
hash_worker = ThreadPoolExecutor(1)  # 64 MB each


async def hash_password(password: str) -> str:
    return await asyncio.get_running_loop().run_in_executor(hash_worker, hasher.hash, password)


def password_matches(password_hash: str, password: str) -> bool:
    try:
        return hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def matching_step(secret: str, code: str, last_step: int = 0) -> int | None:
    totp = pyotp.TOTP(secret)
    current = int(time.time()) // totp.interval
    for step in (current - 1, current, current + 1):
        if step > last_step and pyotp.utils.strings_equal(totp.generate_otp(step), code):
            return step
    return None


def new_totp() -> TotpStartOut:
    secret = pyotp.random_base32()
    uri = pyotp.TOTP(secret).provisioning_uri("admin", issuer_name="Immich Multi Sync")
    qr_svg = io.BytesIO()
    segno.make(uri).save(qr_svg, "svg", dark="#000", light="#fff", omitsize=True, xmldecl=False)
    return TotpStartOut(secret=secret, qr_svg=qr_svg.getvalue().decode())


def is_set_up() -> bool:
    with new_session() as db:
        return db.scalar(select(Admin.id)) is not None


async def check_login(request: Request, data: LoginIn, wrong_status: int = 403) -> None:
    throttle, client = request.app.state.throttle, client_address(request)
    throttle.attempt(client)
    with new_session() as db:
        password_hash = db.scalar(select(Admin.password_hash))
    if not password_hash:
        raise HTTPException(409, "Set up the login first")
    correct = await asyncio.get_running_loop().run_in_executor(
        hash_worker, password_matches, password_hash, data.password
    )
    with new_session() as db:
        admin = db.scalar(select(Admin).where(Admin.password_hash == password_hash))
        step = admin and matching_step(decrypt(admin.totp_secret), data.code, admin.totp_last_step)
        if not correct or not step:
            raise HTTPException(wrong_status, WRONG_LOGIN)
        admin.totp_last_step = step
        db.commit()
    throttle.clear(client)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(request: Request, response: Response) -> None:
    token = secrets.token_urlsafe(32)
    with new_session() as db:
        db.execute(delete(LoginSession).where(LoginSession.expires_at < now()))
        db.add(LoginSession(token_hash=token_hash(token), expires_at=now() + SESSION_AGE))
        db.commit()
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(COOKIE_AGE.total_seconds()),
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
    )


def current_session(request: Request) -> str | None:
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    with new_session() as db:
        session = db.get(LoginSession, token_hash(token))
        if not session or session.expires_at < now():
            return None
        if session.expires_at < now() + SESSION_AGE - timedelta(days=1):
            session.expires_at = now() + SESSION_AGE
            db.commit()
        return session.token_hash


async def require_session(request: Request) -> str:
    session = current_session(request)
    if not session:
        raise HTTPException(401, "Log in to continue")
    return session


def reset_login() -> None:
    with new_session() as db:
        db.execute(delete(Admin))
        db.execute(delete(LoginSession))
        db.commit()
