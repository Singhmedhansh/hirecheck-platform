from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ...core.database import get_db
from ...core.security import safe_filename
from ...models import ProfileImportDraft, UploadedFile, User
from ...models.base import utcnow
from ...schemas.common import Message
from ...schemas.profile import ConsentIn, ImportDraftOut, OnboardingIn, ProfileOut, ProfilePayload
from ...services import container
from ...services.intake.documents import DocumentError, extract_document, mime_for, store_upload, validate_upload
from ...services.profile import apply_payload, cloud_allowed, get_or_create_profile, has_cloud_consent, serialize, set_consent
from ...services.resume.parse import parse_resume
from ..deps import audit, get_current_user, owned, rate_limit

router = APIRouter(tags=["profile"])


@router.get("/profile", response_model=ProfileOut)
def get_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_or_create_profile(db, user)
    db.commit()
    return serialize(p)


@router.put("/profile", response_model=ProfileOut)
def put_profile(body: ProfilePayload, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_or_create_profile(db, user)
    apply_payload(db, user, p, body)
    if body.full_name and body.full_name != user.name:
        user.name = body.full_name
    audit(db, user, "profile.updated", "profile", p.id)
    db.commit()
    db.refresh(p)
    return serialize(p)


def _merge(current: ProfilePayload, draft: ProfilePayload) -> ProfilePayload:
    """Proposal for the review screen: fill empty scalars, append new list items (all unconfirmed)."""
    merged = current.model_copy(deep=True)
    for f in ("full_name", "email", "phone", "city", "country", "headline", "summary", "linkedin_url", "github_url", "portfolio_url"):
        if not getattr(merged, f) and getattr(draft, f):
            setattr(merged, f, getattr(draft, f))
    existing_skills = {s.name.lower() for s in merged.skills}
    merged.skills += [s for s in draft.skills if s.name.lower() not in existing_skills]
    key = lambda e: (e.institution.lower(), e.degree.lower())  # noqa: E731
    have = {key(e) for e in merged.educations}
    merged.educations += [e for e in draft.educations if key(e) not in have]
    have_x = {(e.organisation.lower(), e.role.lower()) for e in merged.experiences}
    merged.experiences += [e for e in draft.experiences if (e.organisation.lower(), e.role.lower()) not in have_x]
    have_p = {p.name.lower() for p in merged.projects}
    merged.projects += [p for p in draft.projects if p.name.lower() not in have_p]
    have_a = {a.title.lower() for a in merged.achievements}
    merged.achievements += [a for a in draft.achievements if a.title.lower() not in have_a]
    return merged


@router.post("/profile/import-resume", response_model=ImportDraftOut, dependencies=[Depends(rate_limit("import", 10))])
async def import_resume(file: UploadFile = File(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = await file.read()
    try:
        ext = validate_upload(file.filename or "", data, allow_images=False)
        doc = extract_document(ext, data)
    except DocumentError as e:
        raise HTTPException(422, e.user_message)
    rel = store_upload(data, ext)
    f = UploadedFile(user_id=user.id, kind="resume", original_name=safe_filename(file.filename or "resume"), stored_path=rel, mime_type=mime_for(ext), size_bytes=len(data))
    db.add(f)
    db.flush()
    router_ = container.get_router(user.id)
    draft, warnings, method, reason = await parse_resume(doc.text, router=router_, allow_cloud=cloud_allowed(db, user, "resume"))
    if reason:
        warnings = [*warnings, reason]
    warnings = [*(doc.warnings or []), *warnings]
    row = ProfileImportDraft(user_id=user.id, file_id=f.id, extracted=draft.model_dump(mode="json"), method=method, warnings=warnings)
    db.add(row)
    audit(db, user, "profile.resume_imported", "import_draft", row.id, method=method)
    db.commit()
    return ImportDraftOut(id=row.id, status=row.status, method=method, warnings=warnings, extracted=draft, degraded_reason=reason)


@router.get("/profile/import-drafts/{draft_id}", response_model=ImportDraftOut)
def get_draft(draft_id: str, merged: bool = False, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = owned(db, ProfileImportDraft, draft_id, user)
    extracted = ProfilePayload.model_validate(row.extracted)
    if merged:
        extracted = _merge(ProfilePayload.model_validate(serialize(get_or_create_profile(db, user)).model_dump()), extracted)
    return ImportDraftOut(id=row.id, status=row.status, method=row.method, warnings=row.warnings, extracted=extracted)


@router.post("/profile/import-drafts/{draft_id}/apply", response_model=ProfileOut)
def apply_draft(draft_id: str, body: ProfilePayload, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The user's reviewed version replaces the profile. Facts the user did not confirm stay unconfirmed."""
    row = owned(db, ProfileImportDraft, draft_id, user)
    if row.status != "pending":
        raise HTTPException(409, "This import was already reviewed.")
    p = get_or_create_profile(db, user)
    apply_payload(db, user, p, body)
    row.status = "applied"
    audit(db, user, "profile.import_applied", "import_draft", row.id)
    db.commit()
    db.refresh(p)
    return serialize(p)


@router.delete("/profile/import-drafts/{draft_id}", response_model=Message)
def discard_draft(draft_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = owned(db, ProfileImportDraft, draft_id, user)
    row.status = "discarded"
    db.commit()
    return Message(message="Import discarded.")


# ---------- onboarding ----------
@router.get("/onboarding")
def onboarding_state(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = serialize(get_or_create_profile(db, user))
    db.commit()
    return {"step": user.onboarding_step, "completed": user.onboarding_completed_at is not None, "completeness": p.completeness, "missing": p.missing}


@router.patch("/onboarding", response_model=Message)
def onboarding_step(body: OnboardingIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.onboarding_step = max(user.onboarding_step, body.step)
    db.commit()
    return Message(message="Saved.")


@router.post("/onboarding/complete", response_model=Message)
def onboarding_complete(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_or_create_profile(db, user)
    if not p.full_name.strip():
        raise HTTPException(422, "Add your name before finishing.")
    user.onboarding_completed_at = utcnow()
    user.onboarding_step = 7
    audit(db, user, "onboarding.completed", "user", user.id)
    db.commit()
    return Message(message="Your workspace is ready.")


# ---------- consent ----------
@router.get("/consents")
def get_consents(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ...core.config import get_settings

    return {
        "platform_allows_cloud_ai": get_settings().allow_cloud_ai_for_personal_data,
        "categories": {c: has_cloud_consent(db, user, c) for c in ("profile", "resume", "job_text")},
        "explanation": "Your profile and resume stay on this computer by default. If the operator enables cloud AI and you opt in below, only that category of data is sent to the configured AI provider for that task.",
    }


@router.put("/consents", response_model=Message)
def put_consent(body: ConsentIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    set_consent(db, user, body.category, body.granted)
    audit(db, user, "consent.changed", "consent", body.category, granted=body.granted)
    db.commit()
    return Message(message="Preference saved.")
