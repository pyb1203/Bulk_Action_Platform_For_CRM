import json
import re
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from pydantic import (
    AliasChoices,
    BaseModel,
    Field,
    computed_field,
    field_validator,
    model_validator,
)

from app.models.bulk_action import (
    ActionType,
    BulkActionDataSource,
    BulkActionStatus,
    EntityType,
    LogStatus,
)

_FIELD_NAME_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_.]*$")


def _parse_optional_json_dict(value: Any, field_name: str) -> dict[str, Any] | None:
    """Parse optional JSON object strings (e.g. from multipart forms) into dicts."""
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        try:
            value = json.loads(stripped)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{field_name} must be a valid JSON object.") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{field_name} must be a JSON object (key-value mapping).")
    return value


class BulkActionCreate(BaseModel):
    account_id: UUID
    entity_type: EntityType
    action_type: ActionType = ActionType.BULK_UPDATE
    data_source: BulkActionDataSource
    payload: dict[str, Any] | None = None
    filter_data: dict[str, Any] | None = Field(
        default=None,
        validation_alias=AliasChoices("filter_data", "filter_criteria"),
    )
    deduplicate_by: str | None = Field(default=None, max_length=100)
    scheduled_at: datetime | None = None

    @field_validator("payload", mode="before")
    @classmethod
    def parse_payload(cls, value: Any) -> dict[str, Any] | None:
        return _parse_optional_json_dict(value, "payload")

    @field_validator("filter_data", mode="before")
    @classmethod
    def parse_filter_data(cls, value: Any) -> dict[str, Any] | None:
        return _parse_optional_json_dict(value, "filter_data")

    @field_validator("deduplicate_by", mode="before")
    @classmethod
    def normalize_deduplicate_by(cls, value: Any) -> str | None:
        if value is None:
            return None
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return None
            if not _FIELD_NAME_PATTERN.fullmatch(stripped):
                raise ValueError(
                    "deduplicate_by must be a valid field name (letters, numbers, underscores, or dots)."
                )
            return stripped
        return value

    @field_validator("scheduled_at", mode="before")
    @classmethod
    def normalize_empty_scheduled_at(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("scheduled_at")
    @classmethod
    def validate_scheduled_at(cls, value: datetime | None) -> datetime | None:
        if value is not None:
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError("scheduled_at must include a timezone (e.g. '2026-12-01T18:00:00Z').")
            if value <= datetime.now(timezone.utc):
                raise ValueError("scheduled_at must be in the future.")
        return value

    @model_validator(mode="after")
    def validate_by_data_source(self) -> "BulkActionCreate":
        if self.data_source == BulkActionDataSource.API_REQUEST:
            if not self.payload:
                raise ValueError("'payload' is required and cannot be empty when data_source is 'api_request'.")
            if not self.filter_data:
                raise ValueError(
                    "'filter_data' is required and cannot be empty when data_source is 'api_request'."
                )
        else:
            if self.payload == {}:
                self.payload = None
            if self.filter_data == {}:
                self.filter_data = None
        return self


class BulkActionResponse(BaseModel):
    id: UUID
    account_id: UUID
    entity_type: EntityType
    action_type: ActionType
    data_source: BulkActionDataSource
    status: BulkActionStatus
    payload: dict[str, Any] | None = None
    filter_data: dict[str, Any] | None = Field(
        default=None,
        validation_alias=AliasChoices("filter_data", "filter_criteria"),
    )
    s3_url: str | None = None
    deduplicate_by: str | None = None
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

    model_config = {"from_attributes": True, "populate_by_name": True}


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
