from fastapi import APIRouter

from . import auth, opportunities, profile, system

router = APIRouter()
router.include_router(system.router)
router.include_router(auth.router)
router.include_router(profile.router)
router.include_router(opportunities.router)

# Later milestones register their routers here as they are added.
for _name in ("discovery", "match", "resumes", "outreach", "agent", "applications"):
    try:
        _mod = __import__(f"{__name__}.{_name}", fromlist=["router"])
    except ModuleNotFoundError as e:  # pragma: no cover - only while milestones are incomplete
        if e.name != f"{__name__}.{_name}":
            raise
        continue
    router.include_router(_mod.router)
