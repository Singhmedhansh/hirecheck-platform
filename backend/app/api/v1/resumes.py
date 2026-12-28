from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...core.config import get_settings
from ...core.database import get_db
from ...core.security import safe_filename, storage_path
from ...models import CoverLetter, Opportunity, ResumeVersion, User
from ...models.base import utcnow
from ...schemas.common import Message
from ...services import container
from ...services.outreach.drafts import TONES, ai_text, cover_letter_template
from ...services.profile import cloud_allowed, confirmed_facts, get_or_create_profile, unconfirmed_count
from ...services.resume.export import letter_docx, letter_pdf, resume_docx, resume_pdf
from ...services.resume.tailor import build_resume
from ..deps import audit, get_current_user, owned, rate_limit

router = APIRouter(tags=["resumes"])


def job_dict(o: Opportunity | None) -> dict:
    if o is None:
        return {}
    return {"role": o.role, "company": o.company, "required_skills": o.required_skills, "preferred_skills": o.preferred_skills, "recruiter_name": o.recruiter_name, "location": o.location, "description": o.description or o.raw_text}


def _resume_out(r: ResumeVersion, with_content: bool = True) -> dict:
    d = {"id": r.id, "opportunity_id": r.opportunity_id, "version": r.version, "template": r.template, "title": r.title, "generated_by": r.generated_by, "warnings": r.warnings,
         "factual_reviewed": r.factual_reviewed, "reviewed_at": r.reviewed_at, "has_docx": bool(r.docx_path), "has_pdf": bool(r.pdf_path), "created_at": r.created_at}
    if with_content:
        d["content"], d["source_facts"] = r.content, r.source_facts
    return d


class GenerateIn(BaseModel):
    opportunity_id: str | None = None
    template: str = Field("classic", pattern="^classic$")
    use_ai: bool = False


@router.post("/resumes/generate", status_code=201, dependencies=[Depends(rate_limit("resume_gen", 15))])
async def generate_resume(body: GenerateIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    opp = owned(db, Opportunity, body.opportunity_id, user) if body.opportunity_id else None
    profile = get_or_create_profile(db, user)
    facts = confirmed_facts(profile)
    if not facts["profile"]["full_name"]:
        raise HTTPException(422, "Add your name to your profile first.")
    content, source_facts, warnings, by = await build_resume(
        facts, job_dict(opp), router=container.get_router(user.id), allow_cloud=cloud_allowed(db, user, "profile"), use_ai=body.use_ai,
    )
    uc = unconfirmed_count(profile)
    if uc:
        warnings.append(f"{uc} item(s) in your profile are unconfirmed and were left out. Confirm them in your profile to include them.")
    n = db.scalar(select(func.count()).select_from(ResumeVersion).where(ResumeVersion.user_id == user.id, ResumeVersion.opportunity_id == (opp.id if opp else None))) or 0
    r = ResumeVersion(user_id=user.id, opportunity_id=opp.id if opp else None, version=n + 1, template=body.template, content=content, source_facts=source_facts,
                      warnings=warnings, generated_by=by, title=f"Resume for {opp.role} at {opp.company}".strip() if opp else "General resume")
    db.add(r)
    audit(db, user, "resume.generated", "resume", r.id, by=by)
    db.commit()
    return _resume_out(r)


@router.get("/resumes")
def list_resumes(opportunity_id: str | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(ResumeVersion).where(ResumeVersion.user_id == user.id)
    if opportunity_id:
        q = q.where(ResumeVersion.opportunity_id == opportunity_id)
    return [_resume_out(r, with_content=False) for r in db.scalars(q.order_by(ResumeVersion.created_at.desc()).limit(100))]


@router.get("/resumes/{rid}")
def get_resume(rid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _resume_out(owned(db, ResumeVersion, rid, user))


class ResumeEditIn(BaseModel):
    content: dict[str, Any]


def _valid_content(c: dict) -> None:
    for key in ("header", "skills", "experience", "projects", "education", "achievements"):
        if key not in c:
            raise HTTPException(422, f"The resume is missing the '{key}' section.")


@router.put("/resumes/{rid}")
def edit_resume(rid: str, body: ResumeEditIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = owned(db, ResumeVersion, rid, user)
    _valid_content(body.content)
    r.content = body.content
    r.factual_reviewed, r.reviewed_at, r.docx_path, r.pdf_path = False, None, "", ""  # edits invalidate review and exports
    db.commit()
    return _resume_out(r)


@router.post("/resumes/{rid}/review", response_model=Message)
def review_resume(rid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = owned(db, ResumeVersion, rid, user)
    r.factual_reviewed, r.reviewed_at = True, utcnow()
    audit(db, user, "resume.reviewed", "resume", r.id)
    db.commit()
    return Message(message="Marked as factually reviewed. You can export it now.")


@router.post("/resumes/{rid}/export")
def export_resume(rid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = owned(db, ResumeVersion, rid, user)
    if not r.factual_reviewed:
        raise HTTPException(409, "Review the resume for factual accuracy before exporting.")
    r.docx_path, r.pdf_path = resume_docx(user.id, r.content), resume_pdf(user.id, r.content)
    audit(db, user, "resume.exported", "resume", r.id)
    db.commit()
    return _resume_out(r, with_content=False)


def _send(rel: str, owner: User, filename: str, media: str):
    if not rel:
        raise HTTPException(404, "That file has not been generated yet.")
    p = storage_path(get_settings().generated_dir, rel)
    if not rel.startswith(owner.id + "/") or not p.is_file():
        raise HTTPException(404, "Not found.")
    return FileResponse(p, media_type=media, filename=safe_filename(filename))


_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@router.get("/resumes/{rid}/download")
def download_resume(rid: str, format: str = "pdf", user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = owned(db, ResumeVersion, rid, user)
    base = f"{r.content.get('header', {}).get('name', 'resume')}-resume-v{r.version}".replace(" ", "_")
    if format == "docx":
        return _send(r.docx_path, user, base + ".docx", _DOCX)
    if format == "pdf":
        return _send(r.pdf_path, user, base + ".pdf", "application/pdf")
    raise HTTPException(422, "Format must be pdf or docx.")


@router.delete("/resumes/{rid}", response_model=Message)
def delete_resume(rid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ...services.account import _remove_file

    r = owned(db, ResumeVersion, rid, user)
    _remove_file(get_settings().generated_dir, r.docx_path)
    _remove_file(get_settings().generated_dir, r.pdf_path)
    db.delete(r)
    db.commit()
    return Message(message="Resume deleted.")


# ===================== cover letters =====================
class LetterIn(BaseModel):
    opportunity_id: str
    tone: str = Field("professional")
    use_ai: bool = False


class LetterEditIn(BaseModel):
    content: str = Field(..., min_length=20, max_length=8000)


def _letter_out(c: CoverLetter) -> dict:
    return {"id": c.id, "opportunity_id": c.opportunity_id, "content": c.content, "generated_by": c.generated_by, "approved_at": c.approved_at, "has_docx": bool(c.docx_path), "has_pdf": bool(c.pdf_path), "created_at": c.created_at}


@router.post("/cover-letters/generate", status_code=201, dependencies=[Depends(rate_limit("letter_gen", 15))])
async def generate_letter(body: LetterIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.tone not in TONES:
        raise HTTPException(422, "Tone must be professional, concise or warm.")
    opp = owned(db, Opportunity, body.opportunity_id, user)
    facts = confirmed_facts(get_or_create_profile(db, user))
    if not facts["profile"]["full_name"]:
        raise HTTPException(422, "Add your name to your profile first.")
    job = job_dict(opp)
    text, by, warnings = None, "template", []
    if body.use_ai:
        text, prov, warnings = await ai_text("cover letter", facts, job, body.tone, container.get_router(user.id), cloud_allowed(db, user, "profile"))
        by = f"ai:{prov}" if text else "template"
    c = CoverLetter(user_id=user.id, opportunity_id=opp.id, content=text or cover_letter_template(facts, job, body.tone), generated_by=by)
    db.add(c)
    db.commit()
    return {**_letter_out(c), "warnings": warnings}


@router.get("/cover-letters")
def list_letters(opportunity_id: str | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(CoverLetter).where(CoverLetter.user_id == user.id)
    if opportunity_id:
        q = q.where(CoverLetter.opportunity_id == opportunity_id)
    return [_letter_out(c) for c in db.scalars(q.order_by(CoverLetter.created_at.desc()).limit(100))]


@router.put("/cover-letters/{cid}")
def edit_letter(cid: str, body: LetterEditIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = owned(db, CoverLetter, cid, user)
    c.content, c.approved_at, c.docx_path, c.pdf_path = body.content, None, "", ""
    db.commit()
    return _letter_out(c)


@router.post("/cover-letters/{cid}/approve")
def approve_letter(cid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = owned(db, CoverLetter, cid, user)
    c.approved_at = utcnow()
    name = get_or_create_profile(db, user).full_name or user.name
    c.docx_path, c.pdf_path = letter_docx(user.id, c.content, name), letter_pdf(user.id, c.content, name)
    db.commit()
    return _letter_out(c)


@router.get("/cover-letters/{cid}/download")
def download_letter(cid: str, format: str = "pdf", user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = owned(db, CoverLetter, cid, user)
    if format == "docx":
        return _send(c.docx_path, user, "cover-letter.docx", _DOCX)
    if format == "pdf":
        return _send(c.pdf_path, user, "cover-letter.pdf", "application/pdf")
    raise HTTPException(422, "Format must be pdf or docx.")
