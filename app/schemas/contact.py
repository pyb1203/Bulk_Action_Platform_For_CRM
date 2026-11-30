from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class ContactCreate(BaseModel):
    account_id: UUID
    name: str = Field(..., min_length=1, max_length=255)
    email: EmailStr
    age: int | None = Field(default=None, ge=0, le=150)
    status: str = Field(default="active", min_length=1, max_length=50)
    custom_fields: dict[str, Any] = Field(default_factory=dict)


class ContactUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    email: EmailStr | None = None
    age: int | None = Field(default=None, ge=0, le=150)
    status: str | None = Field(default=None, min_length=1, max_length=50)
    custom_fields: dict[str, Any] | None = None


class ContactResponse(BaseModel):
    id: UUID
    account_id: UUID
    name: str
    email: str
    age: int | None
    status: str
    custom_fields: dict[str, Any]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
