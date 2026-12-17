from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.writer import append_event
from app.config import get_settings
from app.db import get_db
from app.models.auth import User
from app.schemas.common import LoginRequest, LoginResponse, UserOut
from app.security.deps import ACCESS_COOKIE, CurrentUser
from app.security.passwords import verify_password
from app.security.rate_limit import login_failures
from app.security.tokens import create_access_token

router = APIRouter(prefix="/auth", tags=["auth"])


def to_user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id, email=user.email, full_name=user.full_name,
        role=user.role.name, permissions=list(user.role.permissions),
    )


@router.post("/login", response_model=LoginResponse)
def login(body: LoginRequest, response: Response, db: Annotated[Session, Depends(get_db)]) -> LoginResponse:
    key = body.email.lower()
    wait = login_failures.retry_after(key)
    if wait:
        append_event(db, event_type="auth.login_throttled", entity_type="user", entity_id=key, payload={})
        db.commit()
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many failed sign-in attempts. Try again later.",
                            headers={"Retry-After": str(wait)})
    user = db.scalar(select(User).where(User.email == key))
    if not verify_password(body.password, user.password_hash if user else None) or not user or not user.is_active:
        # Don't record which part was wrong; log only the attempted email.
        login_failures.hit(key)
        append_event(db, event_type="auth.login_failed", entity_type="user",
                     entity_id=body.email.lower(), payload={})
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")

    login_failures.reset(key)
    token = create_access_token(user.id, user.role.name)
    s = get_settings()
    response.set_cookie(
        ACCESS_COOKIE, token, httponly=True, samesite="strict",
        secure=s.app_env != "development", max_age=s.jwt_expires_minutes * 60, path="/",
    )
    append_event(db, event_type="auth.login", entity_type="user", entity_id=user.id, actor_id=user.id, payload={})
    db.commit()
    return LoginResponse(access_token=token, user=to_user_out(user))


@router.post("/logout", status_code=204)
def logout(response: Response) -> None:
    response.delete_cookie(ACCESS_COOKIE, path="/")


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> UserOut:
    return to_user_out(user)
