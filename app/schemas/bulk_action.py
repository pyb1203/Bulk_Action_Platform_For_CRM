from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, computed_field, model_validator

from app.models.bulk_action import ActionType, BulkActionStatus, EntityType, LogStatus


class BulkActionCreate(BaseModel):
    account_id: UUID
    entity_type: EntityType
    action_type: ActionType = ActionType.BULK_UPDATE
    updates: dict[str, Any] = Field(..., min_length=1)
    filter_criteria: dict[str, Any] | None = None
    entity_ids: list[UUID] | None = None
    deduplicate_by: str | None = "email"
    scheduled_at: datetime | None = None

    @model_validator(mode="after")
    def check_target_scope(self) -> "BulkActionCreate":
        if self.filter_criteria is not None and self.entity_ids is not None:
            raise ValueError("Provide either 'filter_criteria' or 'entity_ids', not both.")
        return self


class BulkActionResponse(BaseModel):
    id: UUID
    account_id: UUID
    entity_type: EntityType
    action_type: ActionType
    status: BulkActionStatus
    total_count: int
    processed_count: int
    scheduled_at: datetime | None
    started_at: datetime | None
    completed_at: datetime | None
    error_summary: str | None = None
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def progress_percent(self) -> float:
        if self.total_count == 0:
            return 0.0
        return round((self.processed_count / self.total_count) * 100, 2)

    model_config = {"from_attributes": True}


class BulkActionStatsResponse(BaseModel):
    action_id: UUID = Field(alias="id")
    status: BulkActionStatus
    total_count: int
    processed_count: int
    success_count: int
    failure_count: int
    skipped_count: int

    @computed_field
    @property
    def progress_percent(self) -> float:
        if self.total_count == 0:
            return 0.0
        return round((self.processed_count / self.total_count) * 100, 2)

    model_config = {"from_attributes": True, "populate_by_name": True}


class BulkActionLogResponse(BaseModel):
    id: int
    entity_ref: str | None
    status: LogStatus
    reason: str | None
    details: dict[str, Any] | None
    created_at: datetime

    model_config = {"from_attributes": True}


class BulkActionLogPage(BaseModel):
    logs: list[BulkActionLogResponse]
    next_cursor: int | None = None
