from __future__ import annotations

import csv
import io

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...core.database import get_db
from ...models import DiscoverySource, Opportunity, User
from ...schemas.common import Message
from ...services.discovery.service import Criteria, discover_jobs
from ...services.intake.extract import extract_deterministic
from ...services.matching.engine import compute_match
from ...services.opportunities import create_from_extraction, find_duplicate, opportunity_out
from ...services.profile import get_or_create_profile
from ...providers.search.base import canonical_url
from ..deps import audit, get_current_user, owned, rate_limit

router = APIRouter(tags=["discovery"])


class SourceIn(BaseModel):
    kind: str = Field(..., pattern="^(greenhouse|lever)$")
    token: str = Field(..., min_length=2, max_length=120, pattern=r"^[A-Za-z0-9_\-]+$")
    label: str = Field("", max_length=160)


@router.get("/discovery/sources")
def list_sources(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(DiscoverySource).where(DiscoverySource.user_id == user.id).order_by(DiscoverySource.created_at)).all()
    return [{"id": r.id, "kind": r.kind, "token": r.token, "label": r.label} for r in rows]


@router.get("/discovery/starters")
def starter_boards(_: User = Depends(get_current_user)):
    """Employers with a public job board and roles in India, so a new account has somewhere to look."""
    from ...services.agent.planner import STARTER_BOARDS

    return [{"kind": k, "token": t, "label": name} for k, t, name in STARTER_BOARDS.values()]


@router.post("/discovery/sources", status_code=201)
def add_source(body: SourceIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = DiscoverySource(user_id=user.id, kind=body.kind, token=body.token, label=body.label.strip())
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "That board is already saved.")
    return {"id": row.id, "kind": row.kind, "token": row.token, "label": row.label}


@router.delete("/discovery/sources/{source_id}", response_model=Message)
def delete_source(source_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(owned(db, DiscoverySource, source_id, user))
    db.commit()
    return Message(message="Board removed.")


class DiscoverIn(BaseModel):
    keywords: list[str] = Field(default_factory=list, max_length=8)
    skills: list[str] = Field(default_factory=list, max_length=12)
    location: str = Field("", max_length=120)
    work_mode: str = Field("", max_length=20)
    job_type: str = Field("", max_length=30)
    experience_level: str = Field("", max_length=30)
    use_boards: bool = True
    use_search: bool = True
    limit: int = Field(20, ge=1, le=50)


@router.post("/jobs/discover", dependencies=[Depends(rate_limit("discover", 10))])
async def discover(body: DiscoverIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Runs in the request (board reads take a few seconds). Agent runs use the background worker instead."""
    res = await discover_jobs(db, user, Criteria(**body.model_dump()))
    profile = get_or_create_profile(db, user)
    rows = []
    for o in res.opportunities:
        m = compute_match(profile, o)
        out = opportunity_out(db, o).model_dump(mode="json")
        out["match_score"] = m.score
        rows.append(out)
    rows.sort(key=lambda r: -(r["match_score"] or 0))
    audit(db, user, "discovery.run", "user", user.id, found=len(rows), new=res.new_count)
    db.commit()
    return {"opportunities": rows, "new_count": res.new_count, "sources": res.sources, "notes": res.notes}


@router.post("/jobs/import-csv", dependencies=[Depends(rate_limit("import_csv", 5))])
async def import_csv(file: UploadFile = File(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """CSV with a `url` column (optional: company, role, location). Links are saved, not fetched."""
    data = await file.read()
    if len(data) > 500_000:
        raise HTTPException(422, "That CSV is too large (limit 500 KB).")
    try:
        rows = list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))
    except Exception:
        raise HTTPException(422, "That file could not be read as a CSV.")
    if not rows or "url" not in {k.lower().strip() for k in rows[0]}:
        raise HTTPException(422, "The CSV needs a header row with a 'url' column.")
    created = 0
    for r in rows[:100]:
        r = {k.lower().strip(): (v or "").strip() for k, v in r.items()}
        url = r.get("url", "")
        if not url.lower().startswith(("http://", "https://")) or find_duplicate(db, user, canonical=canonical_url(url)):
            continue
        ex = extract_deterministic(f"{r.get('role','')} at {r.get('company','')}", source_type="csv")
        ex.company_name, ex.role_title, ex.location = r.get("company") or None, r.get("role") or None, r.get("location") or None
        ex.application_url, ex.method = url, "csv"
        create_from_extraction(db, user, ex, raw_text="", source_url=url, source_type="csv")
        created += 1
    db.commit()
    return {"created": created, "skipped": min(len(rows), 100) - created}
