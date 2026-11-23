from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ...core.database import get_db
from ...models import MatchRun, Opportunity, User
from ...services.matching.engine import compute_match
from ...services.opportunities import latest_match
from ...services.profile import get_or_create_profile
from ..deps import get_current_user, owned

router = APIRouter(prefix="/opportunities", tags=["match"])


def _out(m: MatchRun) -> dict:
    return {"id": m.id, "opportunity_id": m.opportunity_id, "score": m.score, "breakdown": m.breakdown, "unknowns": m.unknowns, "skill_gap": m.skill_gap,
            "eligibility_questions": m.eligibility_questions, "created_at": m.created_at,
            "disclaimer": "This is how well your confirmed profile matches the listing. It is not a prediction of being selected, and it is separate from whether the job itself is credible."}


def run_match(db: Session, user: User, opp: Opportunity) -> MatchRun:
    profile = get_or_create_profile(db, user)
    res = compute_match(profile, opp)
    m = MatchRun(user_id=user.id, opportunity_id=opp.id, profile_id=profile.id, score=res.score, breakdown=res.breakdown, unknowns=res.unknowns, skill_gap=res.skill_gap, eligibility_questions=res.eligibility_questions)
    db.add(m)
    db.commit()
    return m


@router.post("/{opp_id}/match")
def match(opp_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _out(run_match(db, user, owned(db, Opportunity, opp_id, user)))


@router.get("/{opp_id}/match")
def get_match(opp_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    o = owned(db, Opportunity, opp_id, user)
    m = latest_match(db, o.id, user.id)
    if m is None:
        raise HTTPException(404, "No match analysis yet.")
    return _out(m)


@router.post("/{opp_id}/skill-gap")
def skill_gap(opp_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    m = run_match(db, user, owned(db, Opportunity, opp_id, user))
    return {"opportunity_id": opp_id, "skill_gap": m.skill_gap, "eligibility_questions": m.eligibility_questions}
