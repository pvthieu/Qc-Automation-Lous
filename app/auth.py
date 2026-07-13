from __future__ import annotations

import base64
import hashlib
import hmac
import secrets

from fastapi import APIRouter, HTTPException, Request, Response, status
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from pydantic import BaseModel, Field

from app.config import get_settings

COOKIE_NAME = "qc_session"
router = APIRouter(prefix="/api/auth", tags=["auth"])

PUBLIC_PATHS = {
    "/health",
    "/login",
    "/api/auth/login",
    "/api/auth/logout",
    "/api/auth/me",
}


def _eq(a: str, b: str) -> bool:
    return hmac.compare_digest(
        hashlib.sha256(a.encode("utf-8")).digest(),
        hashlib.sha256(b.encode("utf-8")).digest(),
    )


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(get_settings().qc_secret_key, salt="qc-session")


def create_session_token(username: str) -> str:
    return _serializer().dumps({"u": username})


def read_session_token(token: str) -> str | None:
    settings = get_settings()
    try:
        data = _serializer().loads(token, max_age=settings.session_max_age)
    except (BadSignature, SignatureExpired, TypeError, ValueError):
        return None
    user = data.get("u") if isinstance(data, dict) else None
    return user if isinstance(user, str) else None


def verify_password(username: str, password: str) -> bool:
    settings = get_settings()
    return _eq(username, settings.qc_username) and _eq(password, settings.qc_password)


def _user_from_basic_header(request: Request) -> str | None:
    header = request.headers.get("authorization") or ""
    if not header.lower().startswith("basic "):
        return None
    try:
        raw = base64.b64decode(header.split(" ", 1)[1]).decode("utf-8")
        username, password = raw.split(":", 1)
    except Exception:  # noqa: BLE001
        return None
    if verify_password(username, password):
        return username
    return None


def get_username_from_request(request: Request) -> str | None:
    cookie = request.cookies.get(COOKIE_NAME)
    if cookie:
        user = read_session_token(cookie)
        if user:
            return user
    return _user_from_basic_header(request)


class LoginBody(BaseModel):
    username: str = Field(min_length=1)
    password: str = Field(min_length=1)


@router.post("/login")
async def login(body: LoginBody, response: Response) -> dict[str, str]:
    if not verify_password(body.username, body.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )
    token = create_session_token(body.username)
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=get_settings().session_max_age,
        path="/",
    )
    return {"status": "ok", "username": body.username}


@router.post("/logout")
async def logout(response: Response) -> dict[str, str]:
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"status": "ok"}


@router.get("/me")
async def me(request: Request) -> dict[str, str | bool]:
    user = get_username_from_request(request)
    if not user:
        return {"authenticated": False}
    return {"authenticated": True, "username": user}


def is_public_path(path: str) -> bool:
    if path in PUBLIC_PATHS:
        return True
    if path.startswith("/static/"):
        return True
    return False
