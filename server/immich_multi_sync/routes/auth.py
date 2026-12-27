from importlib.metadata import version
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import delete, select, update

from immich_multi_sync import auth
from immich_multi_sync.crypto import encrypt
from immich_multi_sync.db import new_session
from immich_multi_sync.models import Admin, LoginSession
from immich_multi_sync.schemas import (
    AuthState,
    CodeIn,
    LoginIn,
    PasswordChangeIn,
    TotpConfirmIn,
    TotpStartIn,
    TotpStartOut,
)
from immich_multi_sync.security import client_address

WRONG_CODE = "The code is not right. Try the next one your app shows"
START_AGAIN = "This setup is no longer valid. Start again to get a new QR code"

router = APIRouter(prefix="/api/auth")
CurrentSession = Annotated[str, Depends(auth.require_session)]


def require_setup() -> None:
    if auth.is_set_up():
        raise HTTPException(409, "The login is already set up")


@router.get("/state")
async def state(request: Request) -> AuthState:
    return AuthState(
        setup_required=not auth.is_set_up(),
        authenticated=auth.current_session(request) is not None,
        version=version("immich-multi-sync"),
    )


@router.post("/setup/totp")
async def start_setup(data: TotpStartIn, request: Request) -> TotpStartOut:
    require_setup()
    totp = auth.new_totp()
    request.app.state.setup_secret = totp.secret
    request.app.state.throttle.clear(client_address(request))
    return totp


@router.post("/setup", status_code=204)
async def finish_setup(data: TotpConfirmIn, request: Request, response: Response) -> None:
    require_setup()
    app, client = request.app.state, client_address(request)
    app.throttle.attempt(client)
    secret = app.setup_secret
    if not secret:
        raise HTTPException(409, START_AGAIN)
    step = auth.matching_step(secret, data.code)
    if not step:
        raise HTTPException(403, WRONG_CODE)
    password_hash = await auth.hash_password(data.password)
    require_setup()
    with new_session() as db:
        db.add(Admin(password_hash=password_hash, totp_secret=encrypt(secret), totp_last_step=step))
        db.commit()
    app.setup_secret = None
    app.throttle.clear(client)
    auth.start_session(request, response)


@router.post("/login", status_code=204)
async def login(data: LoginIn, request: Request, response: Response) -> None:
    await auth.check_login(request, data, wrong_status=401)
    auth.start_session(request, response)


@router.post("/logout", status_code=204)
async def logout(session: CurrentSession, response: Response) -> None:
    with new_session() as db:
        db.execute(delete(LoginSession).where(LoginSession.token_hash == session))
        db.commit()
    response.delete_cookie(auth.COOKIE, httponly=True, samesite="strict")


@router.post("/password", status_code=204)
async def change_password(data: PasswordChangeIn, session: CurrentSession, request: Request) -> None:
    await auth.check_login(request, data)
    password_hash = await auth.hash_password(data.new_password)
    with new_session() as db:
        db.execute(update(Admin).values(password_hash=password_hash))
        db.execute(delete(LoginSession).where(LoginSession.token_hash != session))
        db.commit()


@router.post("/totp")
async def start_new_totp(data: LoginIn, session: CurrentSession, request: Request) -> TotpStartOut:
    await auth.check_login(request, data)
    totp = auth.new_totp()
    request.app.state.new_totp = (session, totp.secret)
    return totp


@router.post("/totp/confirm", status_code=204)
async def confirm_new_totp(data: CodeIn, session: CurrentSession, request: Request) -> None:
    app, client = request.app.state, client_address(request)
    app.throttle.attempt(client)
    owner, secret = app.new_totp or (None, None)
    if owner != session:
        raise HTTPException(409, START_AGAIN)
    step = auth.matching_step(secret, data.code)
    if not step:
        raise HTTPException(403, WRONG_CODE)
    with new_session() as db:
        admin = db.scalar(select(Admin))
        admin.totp_secret, admin.totp_last_step = encrypt(secret), step
        db.commit()
    app.new_totp = None
    app.throttle.clear(client)
