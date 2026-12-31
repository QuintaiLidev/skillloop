from __future__ import annotations

import secrets
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from app.core.config import Settings, get_settings

security = HTTPBasic(auto_error=False)


def require_basic_auth(
    request: Request,
    credentials: Annotated[HTTPBasicCredentials | None, Depends(security)],
) -> None:
    if getattr(request.state, "web_authenticated", False):
        return
    settings = get_settings()
    if not settings.auth_enabled:
        return

    if credentials is None:
        raise_auth_error()

    if not matches(settings, credentials.username, credentials.password):
        raise_auth_error()


def matches(settings: Settings, username: str, password: str) -> bool:
    user_ok = secrets.compare_digest(username.encode(), (settings.auth_username or "").encode())
    pass_ok = secrets.compare_digest(password.encode(), (settings.auth_password or "").encode())
    return bool(settings.auth_username and settings.auth_password and user_ok and pass_ok)


def raise_auth_error() -> None:
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required.",
        headers={"WWW-Authenticate": "Basic"},
    )
