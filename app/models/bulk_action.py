import enum
import uuid
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Enum, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class EntityType(str, enum.Enum):
    CONTACT = "contact"
    COMPANY = "company"
    LEAD = "lead"
    OPPORTUNITY = "opportunity"
    TASK = "task"


class ActionType(str, enum.Enum):
    BULK_UPDATE = "bulk_update"


class BulkActionStatus(str, enum.Enum):
    SCHEDULED = "scheduled"
    QUEUED = "queued"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    PARTIALLY_FAILED = "partially_failed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class BulkActionDataSource(str, enum.Enum):
    CSV_UPLOAD = "csv_upload"
    API_REQUEST = "api_request"


class BatchStatus(str, enum.Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class LogStatus(str, enum.Enum):
    SUCCESS = "success"
    FAILURE = "failure"
    SKIPPED = "skipped"


class BulkAction(TimestampMixin, Base):
    __tablename__ = "bulk_actions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )

    entity_type: Mapped[EntityType] = mapped_column(
        Enum(EntityType, name="entity_type_enum", values_callable=lambda obj: [e.value for e in obj]),
        nullable=False,
    )
    action_type: Mapped[ActionType] = mapped_column(
        Enum(ActionType, name="action_type_enum", values_callable=lambda obj: [e.value for e in obj]),
        nullable=False,
    )
    status: Mapped[BulkActionStatus] = mapped_column(
        Enum(
            BulkActionStatus,
            name="bulk_action_status_enum",
            values_callable=lambda obj: [e.value for e in obj],
        ),
        default=BulkActionStatus.QUEUED,
        nullable=False,
        index=True,
    )

    data_source: Mapped[BulkActionDataSource] = mapped_column(
        Enum(
            BulkActionDataSource,
            name="data_source_enum",
            values_callable=lambda obj: [e.value for e in obj],
        ),
        nullable=False,
    )
    payload: Mapped[dict | None] = mapped_column(JSONB, default=None, nullable=True)
    filter_criteria: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    s3_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    deduplicate_by: Mapped[str | None] = mapped_column(String(100), nullable=True)

    total_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    processed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    success_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failure_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    skipped_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    batches: Mapped[list["BulkActionBatch"]] = relationship(
        back_populates="bulk_action", cascade="all, delete-orphan"
    )


class BulkActionBatch(Base):
    __tablename__ = "bulk_action_batches"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    bulk_action_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("bulk_actions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    batch_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[BatchStatus] = mapped_column(
        Enum(BatchStatus, name="batch_status_enum", values_callable=lambda obj: [e.value for e in obj]),
        default=BatchStatus.PENDING,
        nullable=False,
    )

    taskiq_task_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    batch_size: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    chunk_spec: Mapped[dict] = mapped_column(JSONB, nullable=False)

    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    bulk_action: Mapped["BulkAction"] = relationship(back_populates="batches")

    __table_args__ = (Index("ix_batches_action_status", "bulk_action_id", "status"),)


class BulkActionLog(Base):
    __tablename__ = "bulk_action_logs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    bulk_action_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("bulk_actions.id", ondelete="CASCADE"), nullable=False
    )
    bulk_action_batch_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("bulk_action_batches.id", ondelete="SET NULL"), nullable=True
    )

    # Single polymorphic reference: UUID string for DB rows or email/row index for CSV inputs
    entity_ref: Mapped[str | None] = mapped_column(String(320), nullable=True)
    status: Mapped[LogStatus] = mapped_column(
        Enum(LogStatus, name="log_status_enum", values_callable=lambda obj: [e.value for e in obj]),
        nullable=False,
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    details: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (Index("ix_logs_action_status_id", "bulk_action_id", "status", "id"),)


class BulkActionSeenKey(Base):
    __tablename__ = "bulk_action_seen_keys"

    bulk_action_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("bulk_actions.id", ondelete="CASCADE"), primary_key=True
    )
    dedup_key: Mapped[str] = mapped_column(String(320), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
