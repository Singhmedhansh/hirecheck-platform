"""Account-level data operations: export everything a user owns, and delete it (files included)."""
from __future__ import annotations

import logging
from datetime import date, datetime
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.database import Base
from ..core.security import storage_path
from ..models import CoverLetter, ResumeVersion, UploadedFile, User
from ..models.base import utcnow

log = logging.getLogger(__name__)

_KEEP_ACCOUNT_TABLES = {"users", "user_sessions", "user_settings"}
_SECRET_COLUMNS = {"encrypted_secret", "password_hash", "token_digest", "state_digest", "code_verifier"}


def _user_tables():
    for table in Base.metadata.sorted_tables:
        if "user_id" in table.c:
            yield table


def _remove_file(root: str, relative: str) -> None:
    if not relative:
        return
    try:
        p = storage_path(root, relative)
        if p.is_file():
            p.unlink()
    except Exception:  # pragma: no cover - best effort
        log.warning("Could not remove stored file %s", relative)


def delete_user_files(db: Session, user_id: str) -> int:
    s = get_settings()
    n = 0
    for f in db.scalars(select(UploadedFile).where(UploadedFile.user_id == user_id)):
        _remove_file(s.upload_dir, f.stored_path)
        n += 1
    for r in db.scalars(select(ResumeVersion).where(ResumeVersion.user_id == user_id)):
        _remove_file(s.generated_dir, r.docx_path)
        _remove_file(s.generated_dir, r.pdf_path)
        n += 1
    for c in db.scalars(select(CoverLetter).where(CoverLetter.user_id == user_id)):
        _remove_file(s.generated_dir, c.docx_path)
        _remove_file(s.generated_dir, c.pdf_path)
        n += 1
    return n


def delete_user_data(db: Session, user: User, *, delete_account: bool) -> None:
    """Remove every row and stored file the user owns. Optionally remove the account itself."""
    delete_user_files(db, user.id)
    for table in reversed(list(_user_tables())):
        if table.name in _KEEP_ACCOUNT_TABLES or table.name == "users":
            continue
        db.execute(delete(table).where(table.c.user_id == user.id))
    if delete_account:
        db.delete(user)
    db.commit()


def _jsonable(v):
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    return v


def export_user_data(db: Session, user: User) -> dict:
    out: dict = {"exported_at": utcnow().isoformat(), "account": {"id": user.id, "email": user.email, "name": user.name}, "data": {}}
    for table in _user_tables():
        if table.name in {"users", "user_sessions"}:
            continue
        rows = db.execute(select(table).where(table.c.user_id == user.id)).mappings().all()
        out["data"][table.name] = [{k: _jsonable(v) for k, v in dict(r).items() if k not in _SECRET_COLUMNS} for r in rows]
    return out
