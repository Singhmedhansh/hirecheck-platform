from __future__ import annotations

from datetime import timedelta

from email_validator import EmailNotValidError, validate_email
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ...core.config import get_settings
from ...core.database import get_db
from ...core.security import (
    DUMMY_HASH,
    hash_password,
    new_token,
    password_problems,
    token_digest,
    verify_password,
)
from ...models import CandidateProfile, User, UserSession, UserSettings
from ...models.base import utcnow
from ...schemas.common import ChangePasswordIn, DeleteAccountIn, LoginIn, Message, RegisterIn, UserOut
from ...services.account import delete_user_data
from ..deps import SESSION_COOKIE, _aware, audit, get_current_user

router = APIRouter(prefix="/auth", tags=["auth"])

MAX_FAILED = 5
LOCK_MINUTES = 10


def _normalise_email(raw: str) -> str:
    try:
        return validate_email(raw.strip(), check_deliverability=False).normalized.lower()
    except EmailNotValidError as e:
        raise HTTPException(422, f"Enter a valid email address. ({e})")


def _start_session(db: Session, user: User, request: Request, response: Response) -> None:
    s = get_settings()
    token = new_token()
    db.add(
        UserSession(
            user_id=user.id,
            token_digest=token_digest(token),
            expires_at=utcnow() + timedelta(days=s.session_days),
            user_agent=(request.headers.get("user-agent") or "")[:300],
        )
    )
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=s.session_days * 86400,
        httponly=True,
        samesite="lax",
        secure=s.cookie_secure,
        path="/",
    )


@router.post("/register", response_model=UserOut, status_code=201)
def register(body: RegisterIn, request: Request, response: Response, db: Session = Depends(get_db)):
    email = _normalise_email(body.email)
    problems = password_problems(body.password)
    if problems:
        raise HTTPException(422, " ".join(problems))
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "An account with this email already exists. Sign in instead.")
    user = User(email=email, name=body.name.strip(), password_hash=hash_password(body.password))
    db.add(user)
    db.flush()
    db.add(UserSettings(user_id=user.id, agent_settings_json={}))
    db.add(CandidateProfile(user_id=user.id, full_name=user.name, email=email))
    audit(db, user, "auth.register", "user", user.id)
    _start_session(db, user, request, response)
    db.commit()
    return user


@router.post("/login", response_model=UserOut)
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    try:  # the same normalisation registration applies, so what was stored is what is looked up
        email = _normalise_email(body.email)
    except HTTPException:
        email = body.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    generic = HTTPException(401, "Email or password is incorrect.")
    if user is None:
        verify_password(body.password, DUMMY_HASH)
        raise generic
    if user.locked_until and _aware(user.locked_until) > utcnow():
        raise HTTPException(429, "Too many failed attempts. Try again in a few minutes.")
    if not user.is_active or not verify_password(body.password, user.password_hash):
        user.failed_logins += 1
        if user.failed_logins >= MAX_FAILED:
            user.locked_until = utcnow() + timedelta(minutes=LOCK_MINUTES)
            user.failed_logins = 0
        db.commit()
        raise generic
    user.failed_logins = 0
    user.locked_until = None
    audit(db, user, "auth.login", "user", user.id)
    _start_session(db, user, request, response)
    db.commit()
    return user


@router.post("/logout", response_model=Message)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        db.execute(delete(UserSession).where(UserSession.token_digest == token_digest(token)))
        db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")
    return Message(message="Signed out.")


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.post("/change-password", response_model=Message)
def change_password(body: ChangePasswordIn, user: User = Depends(get_current_user), db: Session = Depends(get_db), request: Request = None):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "Current password is incorrect.")
    problems = password_problems(body.new_password)
    if problems:
        raise HTTPException(422, " ".join(problems))
    user.password_hash = hash_password(body.new_password)
    keep = request.cookies.get(SESSION_COOKIE) if request else None
    q = delete(UserSession).where(UserSession.user_id == user.id)
    if keep:
        q = q.where(UserSession.token_digest != token_digest(keep))
    db.execute(q)  # sign out every other device
    audit(db, user, "auth.password_changed", "user", user.id)
    db.commit()
    return Message(message="Password updated. Other devices were signed out.")


@router.delete("/account", response_model=Message)
def delete_account(body: DeleteAccountIn, response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.confirm != "DELETE":
        raise HTTPException(400, 'Type "DELETE" to confirm.')
    if not verify_password(body.password, user.password_hash):
        raise HTTPException(400, "Password is incorrect.")
    delete_user_data(db, user, delete_account=True)
    response.delete_cookie(SESSION_COOKIE, path="/")
    return Message(message="Your account and all its data were deleted.")
