from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ...core.config import get_settings
from ...core.database import get_db
from ...core.security import safe_filename
from ...models import Opportunity, UploadedFile, User, VerificationRun
from ...providers.ats.base import AtsError, parse_ats_url
from ...schemas.common import Message
from ...schemas.extraction import ExtractedOpportunity
from ...schemas.opportunity import OpportunityManual, OpportunityOut, OpportunityText, OpportunityUpdate, OpportunityUrl, VerificationOut
from ...services import container
from ...services.intake.documents import DocumentError, extract_document, mime_for, store_upload, validate_upload
from ...services.intake.extract import apply_html_hints, extract_deterministic, extract_from_html, extract_opportunity
from ...services.intake.safe_fetch import FetchBlocked
from ...services.matching.skills import normalise_skill
from ...services.opportunities import (
    create_from_extraction,
    find_duplicate,
    latest_run,
    opportunity_out,
    refresh_derived_fields,
    run_verification,
    verification_out,
)
from ..deps import audit, get_current_user, owned, rate_limit

router = APIRouter(prefix="/opportunities", tags=["opportunities"])


def _agent_thresholds(db: Session, user: User) -> tuple[float, float]:
    from ...models import UserSettings

    s = db.scalar(select(UserSettings).where(UserSettings.user_id == user.id))
    cfg = (s.agent_settings_json if s else {}) or {}
    return float(cfg.get("min_credibility", 0)), float(cfg.get("min_coverage", 0)) / 100


def _vout(db: Session, user: User, run) -> VerificationOut:
    min_score, min_cov = _agent_thresholds(db, user)
    return verification_out(db, run, min_score=min_score, min_cov=min_cov)


async def _store_extracted(db: Session, user: User, ex: ExtractedOpportunity, *, raw: str, source_url: str, source_type: str, **extra) -> OpportunityOut:
    opp = create_from_extraction(db, user, ex, raw_text=raw, source_url=source_url, source_type=source_type, **extra)
    audit(db, user, "opportunity.created", "opportunity", opp.id, source=source_type)
    db.commit()
    return opportunity_out(db, opp)


@router.post("", response_model=OpportunityOut, status_code=201, dependencies=[Depends(rate_limit("opp_create", 30))])
async def create_from_text(body: OpportunityText, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ex = await extract_opportunity(body.text, router=container.get_router(user.id), allow_cloud=True, source_type="user_text")
    # Text that begins "DEMO DATA" is a labelled sample: it is flagged so it can never be mistaken for a live result.
    is_demo = body.text.lstrip().upper().startswith("DEMO DATA")
    return await _store_extracted(db, user, ex, raw=body.text, source_url="", source_type="user_text", is_demo=is_demo)


@router.post("/manual", response_model=OpportunityOut, status_code=201)
async def create_manual(body: OpportunityManual, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not (body.company.strip() or body.role.strip() or body.description.strip()):
        raise HTTPException(422, "Enter at least the company, the role or a description.")
    ex = extract_deterministic(body.description or f"{body.role} at {body.company}", source_type="manual")
    ex.company_name, ex.role_title = body.company.strip() or ex.company_name, body.role.strip() or ex.role_title
    ex.location = body.location.strip() or ex.location
    ex.salary_or_stipend = body.salary_text.strip() or ex.salary_or_stipend
    if body.employment_type != "unknown":
        ex.employment_type = body.employment_type  # type: ignore[assignment]
    if body.work_mode != "unknown":
        ex.work_mode = body.work_mode  # type: ignore[assignment]
    ex.application_url = body.application_url.strip() or ex.application_url
    ex.recruiter_email = body.recruiter_email.strip().lower() or ex.recruiter_email
    ex.company_domain = body.company_domain.strip().lower() or ex.company_domain
    ex.method = "manual"
    opp = create_from_extraction(db, user, ex, raw_text=body.description, source_url="", source_type="manual")
    opp.reviewed = True
    refresh_derived_fields(opp)
    audit(db, user, "opportunity.created", "opportunity", opp.id, source="manual")
    db.commit()
    return opportunity_out(db, opp)


@router.post("/ingest-url", response_model=OpportunityOut, status_code=201, dependencies=[Depends(rate_limit("opp_url", 15))])
async def ingest_url(body: OpportunityUrl, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    url = body.url.strip()
    if not url.lower().startswith(("http://", "https://")):
        url = "https://" + url
    # Official ATS job link: read the public API rather than a JavaScript-heavy page.
    parsed = parse_ats_url(url)
    if parsed and parsed[2]:
        provider, board, job_id = parsed
        reader = container.ats_reader(provider, board)
        try:
            post = await reader.get_job(job_id)
            company = ""
            if provider == "greenhouse":
                try:
                    company = await reader.board_name()  # type: ignore[attr-defined]
                except AtsError:
                    company = ""
            ex = extract_deterministic(f"{post.title}\n{post.description}", source_type="url")
            ex.role_title, ex.location, ex.company_name = post.title, post.location or ex.location, company or None
            ex.application_url, ex.method = post.apply_url or post.url or url, f"{provider}_api"
            ex.spans.update({"role_title": f"{provider} API title", "location": f"{provider} API location"})
            dup = find_duplicate(db, user, canonical=post.url or url, external_id=post.external_id, ats_board=board)
            if dup:
                return opportunity_out(db, dup)
            return await _store_extracted(db, user, ex, raw=post.description, source_url=post.url or url, source_type=provider, ats=provider, ats_board=board, external_id=post.external_id)
        except AtsError:
            pass  # fall back to the generic page fetch below
    try:
        res = await container.get_fetcher().fetch(url)
    except FetchBlocked as e:
        raise HTTPException(422, {"message": e.user_message, "code": e.code, "fallback": "Paste the job description text instead."})
    if res.status >= 400:
        raise HTTPException(422, {"message": f"The website answered with an error ({res.status}).", "code": "http_error", "fallback": "Paste the job description text instead."})
    hints: dict = {}
    if res.content_type == "application/pdf":
        try:
            text = extract_document("pdf", res.body).text
        except DocumentError as e:
            raise HTTPException(422, e.user_message)
    elif "html" in res.content_type or not res.content_type:
        text, hints = extract_from_html(res.text, res.url)
    else:
        text = res.text
    if len(text.strip()) < 60:
        raise HTTPException(422, {"message": "That page has no readable job text (it may need JavaScript or a login).", "code": "no_text", "fallback": "Paste the job description text instead."})
    ex = await extract_opportunity(text, router=container.get_router(user.id), allow_cloud=True, source_type="url", html_hints=hints, url=res.url)
    dup = find_duplicate(db, user, canonical=res.url)
    if dup:
        return opportunity_out(db, dup)
    out = await _store_extracted(db, user, ex, raw=text, source_url=res.url, source_type="url")
    if res.truncated:
        out.warnings.append("The page was very large, so only the first part was read.")
    return out


@router.post("/upload", response_model=OpportunityOut, status_code=201, dependencies=[Depends(rate_limit("opp_upload", 15))])
async def upload_document(file: UploadFile = File(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = await file.read()
    try:
        ext = validate_upload(file.filename or "", data, allow_images=True)
        doc = extract_document(ext, data)
    except DocumentError as e:
        raise HTTPException(422, {"message": e.user_message, "code": e.code, "fallback": "Paste the text instead."})
    rel = store_upload(data, ext)
    db.add(UploadedFile(user_id=user.id, kind="job_document" if ext != "png" and ext != "jpg" else "image", original_name=safe_filename(file.filename or "document"), stored_path=rel, mime_type=mime_for(ext), size_bytes=len(data)))
    ex = await extract_opportunity(doc.text, router=container.get_router(user.id), allow_cloud=True, source_type="upload")
    ex.warnings += doc.warnings or []
    return await _store_extracted(db, user, ex, raw=doc.text, source_url="", source_type="upload")


@router.get("", response_model=list[OpportunityOut])
def list_opportunities(
    q: str = "", source: str = "", limit: int = Query(50, le=200), offset: int = 0,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    stmt = select(Opportunity).where(Opportunity.user_id == user.id)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Opportunity.company.ilike(like), Opportunity.role.ilike(like), Opportunity.location.ilike(like)))
    if source:
        stmt = stmt.where(Opportunity.source_type == source)
    rows = db.scalars(stmt.order_by(Opportunity.created_at.desc()).limit(limit).offset(offset)).all()
    return [opportunity_out(db, o) for o in rows]


@router.get("/{opp_id}", response_model=OpportunityOut)
def get_opportunity(opp_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return opportunity_out(db, owned(db, Opportunity, opp_id, user))


@router.patch("/{opp_id}", response_model=OpportunityOut)
def update_opportunity(opp_id: str, body: OpportunityUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    o = owned(db, Opportunity, opp_id, user)
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is None:
            continue
        if k in ("required_skills", "preferred_skills"):
            v = list(dict.fromkeys(normalise_skill(x) for x in v if x.strip()))
        if k == "recruiter_email":
            v = v.strip().lower()
        setattr(o, k, v)
    o.reviewed = True
    refresh_derived_fields(o)
    db.commit()
    return opportunity_out(db, o)


@router.delete("/{opp_id}", response_model=Message)
def delete_opportunity(opp_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    o = owned(db, Opportunity, opp_id, user)
    db.delete(o)
    audit(db, user, "opportunity.deleted", "opportunity", opp_id)
    db.commit()
    return Message(message="Opportunity deleted.")


@router.post("/{opp_id}/verify", response_model=VerificationOut, dependencies=[Depends(rate_limit("verify", get_settings().verify_rate_per_minute))])
async def verify(opp_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    o = owned(db, Opportunity, opp_id, user)
    run = await run_verification(db, user, o)
    audit(db, user, "opportunity.verified", "verification", run.id, verdict=run.verdict)
    db.commit()
    return _vout(db, user, run)


@router.get("/{opp_id}/verification", response_model=VerificationOut)
def latest_verification(opp_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    o = owned(db, Opportunity, opp_id, user)
    run = latest_run(db, o.id)
    if run is None:
        raise HTTPException(404, "This opportunity has not been verified yet.")
    return _vout(db, user, run)


@router.get("/{opp_id}/evidence")
def evidence(opp_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    o = owned(db, Opportunity, opp_id, user)
    run = latest_run(db, o.id)
    return verification_out(db, run).evidence if run else []


@router.get("/{opp_id}/history")
def history(opp_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    o = owned(db, Opportunity, opp_id, user)
    runs = db.scalars(select(VerificationRun).where(VerificationRun.opportunity_id == o.id).order_by(VerificationRun.checked_at.desc()).limit(20)).all()
    return [{"id": r.id, "score": r.score, "verdict": r.verdict, "risk_level": r.risk_level, "checked_at": r.checked_at} for r in runs]
