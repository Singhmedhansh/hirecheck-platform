from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Message(BaseModel):
    message: str


class UserOut(ORM):
    id: str
    email: str
    name: str
    onboarding_step: int
    onboarding_completed_at: datetime | None = None


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    email: str = Field(max_length=254)
    password: str = Field(min_length=1, max_length=200)


class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(max_length=200)


class DeleteAccountIn(BaseModel):
    password: str
    confirm: str  # must equal "DELETE"


class Degraded(BaseModel):
    """Typed marker used when every provider failed and a deterministic fallback was used."""

    degraded: bool = False
    reason: str = ""
    provider: str = ""
    extra: dict[str, Any] = Field(default_factory=dict)
