"""FastAPI dependencies for authentication and authorization."""

from collections.abc import Callable
from typing import Annotated

import jwt
from fastapi import Cookie, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.auth import User
from app.security.tokens import decode_access_token

ACCESS_COOKIE = "fg_access"

_unauthorized = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Not authenticated",
    headers={"WWW-Authenticate": "Bearer"},
)


def get_current_user(
    db: Annotated[Session, Depends(get_db)],
    authorization: Annotated[str | None, Header()] = None,
    fg_access: Annotated[str | None, Cookie()] = None,
) -> User:
    """Accepts a Bearer token (API clients, tests) or the httpOnly cookie (browser)."""
    token = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:]
    elif fg_access:
        token = fg_access
    if not token:
        raise _unauthorized
    try:
        claims = decode_access_token(token)
        user_id = int(claims["sub"])
    except (jwt.PyJWTError, ValueError, KeyError):
        raise _unauthorized from None
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise _unauthorized
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_permission(permission: str) -> Callable[[User], User]:
    def checker(user: CurrentUser) -> User:
        if not user.has_permission(permission):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Missing permission: {permission}")
        return user

    return checker
