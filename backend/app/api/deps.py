from __future__ import annotations

import time
from collections import defaultdict, deque
from typing import TypeVar

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.database import get_db
from ..core.security import token_digest
from ..models import AuditEvent, User, UserSession
from ..models.base import utcnow

SESSION_COOKIE = "hc_session"
T = TypeVar("T")


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in to continue.")
    sess = db.scalar(select(UserSession).where(UserSession.token_digest == token_digest(token)))
    if sess is None or _aware(sess.expires_at) <= utcnow():
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Your session has expired. Sign in again.")
    user = db.get(User, sess.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in to continue.")
    return user


def _aware(dt):
    from datetime import timezone

    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def owned(db: Session, model: type[T], obj_id: str, user: User) -> T:
    """Fetch a row only if it belongs to `user`. A foreign or missing id is an identical 404."""
    obj = db.get(model, obj_id)
    if obj is None or getattr(obj, "user_id", None) != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found.")
    return obj


def audit(db: Session, user: User | None, event_type: str, entity_type: str = "", entity_id: str = "", **details) -> None:
    db.add(AuditEvent(user_id=user.id if user else None, event_type=event_type, entity_type=entity_type, entity_id=entity_id, details=details))


# ---- tiny in-memory rate limiter (single local process) ----
_hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)


def rate_limit(bucket: str, per_minute: int):
    def dep(user: User = Depends(get_current_user)) -> None:
        now = time.monotonic()
        q = _hits[(bucket, user.id)]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= per_minute:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many requests. Wait a moment and try again.")
        q.append(now)

    return dep


def reset_rate_limits() -> None:
    _hits.clear()


def allowed_origins() -> set[str]:
    s = get_settings()
    base = {s.frontend_origin}
    # 127.0.0.1 and localhost are interchangeable for a local install.
    base |= {o.replace("127.0.0.1", "localhost") for o in list(base)}
    return base
