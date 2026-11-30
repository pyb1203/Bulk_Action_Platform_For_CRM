from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class AccountCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    email: EmailStr | None = None
    rate_limit_per_min: int = Field(default=10000, ge=1, le=1_000_000)


class AccountUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    email: EmailStr | None = None
    rate_limit_per_min: int | None = Field(default=None, ge=1, le=1_000_000)
    is_active: bool | None = None


class AccountResponse(BaseModel):
    id: UUID
    name: str
    email: EmailStr | None
    rate_limit_per_min: int
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
