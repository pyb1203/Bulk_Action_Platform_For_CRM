"""Initial schema for CRM bulk action platform.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-11-30 19:05:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0001_initial_schema"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

entity_type_enum = postgresql.ENUM(
    "contact", "company", "lead", "opportunity", "task",
    name="entity_type_enum",
    create_type=False,
)
action_type_enum = postgresql.ENUM(
    "bulk_update",
    name="action_type_enum",
    create_type=False,
)
bulk_action_status_enum = postgresql.ENUM(
    "scheduled", "queued", "in_progress", "completed", "partially_failed", "failed", "cancelled",
    name="bulk_action_status_enum",
    create_type=False,
)
batch_status_enum = postgresql.ENUM(
    "pending", "processing", "completed", "failed",
    name="batch_status_enum",
    create_type=False,
)
log_status_enum = postgresql.ENUM(
    "success", "failure", "skipped",
    name="log_status_enum",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()
    entity_type_enum.create(bind, checkfirst=True)
    action_type_enum.create(bind, checkfirst=True)
    bulk_action_status_enum.create(bind, checkfirst=True)
    batch_status_enum.create(bind, checkfirst=True)
    log_status_enum.create(bind, checkfirst=True)

    op.create_table(
        "accounts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("rate_limit_per_min", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email"),
    )

    op.create_table(
        "account_rate_limits",
        sa.Column("account_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("event_count", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("account_id", "window_start"),
    )

    op.create_table(
        "contacts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("account_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("age", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("custom_fields", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_contacts_account_email", "contacts", ["account_id", "email"], unique=False)
    op.create_index("ix_contacts_account_id", "contacts", ["account_id"], unique=False)
    op.create_index("ix_contacts_account_id_id", "contacts", ["account_id", "id"], unique=False)

    op.create_table(
        "bulk_actions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("account_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("entity_type", entity_type_enum, nullable=False),
        sa.Column("action_type", action_type_enum, nullable=False),
        sa.Column("status", bulk_action_status_enum, nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("filter_criteria", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("total_count", sa.Integer(), nullable=False),
        sa.Column("processed_count", sa.Integer(), nullable=False),
        sa.Column("success_count", sa.Integer(), nullable=False),
        sa.Column("failure_count", sa.Integer(), nullable=False),
        sa.Column("skipped_count", sa.Integer(), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_summary", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_bulk_actions_account_id", "bulk_actions", ["account_id"], unique=False)
    op.create_index("ix_bulk_actions_scheduled_at", "bulk_actions", ["scheduled_at"], unique=False)
    op.create_index("ix_bulk_actions_status", "bulk_actions", ["status"], unique=False)

    op.create_table(
        "bulk_action_batches",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("bulk_action_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("batch_number", sa.Integer(), nullable=False),
        sa.Column("status", batch_status_enum, nullable=False),
        sa.Column("taskiq_task_id", sa.String(length=255), nullable=True),
        sa.Column("batch_size", sa.Integer(), nullable=False),
        sa.Column("chunk_spec", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("retry_count", sa.Integer(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["bulk_action_id"], ["bulk_actions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_batches_action_status", "bulk_action_batches", ["bulk_action_id", "status"], unique=False)
    op.create_index(
        "ix_bulk_action_batches_bulk_action_id", "bulk_action_batches", ["bulk_action_id"], unique=False
    )

    op.create_table(
        "bulk_action_logs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("bulk_action_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("batch_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("entity_ref", sa.String(length=320), nullable=True),
        sa.Column("status", log_status_enum, nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["batch_id"], ["bulk_action_batches.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["bulk_action_id"], ["bulk_actions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_logs_action_status_id", "bulk_action_logs", ["bulk_action_id", "status", "id"], unique=False
    )

    op.create_table(
        "bulk_action_seen_keys",
        sa.Column("bulk_action_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("dedup_key", sa.String(length=320), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["bulk_action_id"], ["bulk_actions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("bulk_action_id", "dedup_key"),
    )


def downgrade() -> None:
    op.drop_table("bulk_action_seen_keys")
    op.drop_index("ix_logs_action_status_id", table_name="bulk_action_logs")
    op.drop_table("bulk_action_logs")
    op.drop_index("ix_bulk_action_batches_bulk_action_id", table_name="bulk_action_batches")
    op.drop_index("ix_batches_action_status", table_name="bulk_action_batches")
    op.drop_table("bulk_action_batches")
    op.drop_index("ix_bulk_actions_status", table_name="bulk_actions")
    op.drop_index("ix_bulk_actions_scheduled_at", table_name="bulk_actions")
    op.drop_index("ix_bulk_actions_account_id", table_name="bulk_actions")
    op.drop_table("bulk_actions")
    op.drop_index("ix_contacts_account_id_id", table_name="contacts")
    op.drop_index("ix_contacts_account_id", table_name="contacts")
    op.drop_index("ix_contacts_account_email", table_name="contacts")
    op.drop_table("contacts")
    op.drop_table("account_rate_limits")
    op.drop_table("accounts")

    bind = op.get_bind()
    log_status_enum.drop(bind, checkfirst=True)
    batch_status_enum.drop(bind, checkfirst=True)
    bulk_action_status_enum.drop(bind, checkfirst=True)
    action_type_enum.drop(bind, checkfirst=True)
    entity_type_enum.drop(bind, checkfirst=True)
