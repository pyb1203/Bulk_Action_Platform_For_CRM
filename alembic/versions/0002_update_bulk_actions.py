"""Update bulk_actions for data_source, s3_url, deduplicate_by, nullable payload, and log batch fk rename.

Revision ID: 0002_update_bulk_actions
Revises: 0001_initial_schema
Create Date: 2026-12-01 18:58:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0002_update_bulk_actions"
down_revision: Union[str, Sequence[str], None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

data_source_enum = postgresql.ENUM(
    "csv_upload",
    "api_request",
    name="data_source_enum",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()
    data_source_enum.create(bind, checkfirst=True)

    op.add_column(
        "bulk_actions",
        sa.Column(
            "data_source",
            data_source_enum,
            nullable=False,
            server_default="api_request",
        ),
    )
    op.alter_column("bulk_actions", "data_source", server_default=None)

    op.alter_column(
        "bulk_actions",
        "payload",
        existing_type=postgresql.JSONB(astext_type=sa.Text()),
        nullable=True,
    )
    op.add_column("bulk_actions", sa.Column("s3_url", sa.Text(), nullable=True))
    op.add_column("bulk_actions", sa.Column("deduplicate_by", sa.String(length=100), nullable=True))

    op.alter_column(
        "bulk_action_logs",
        "batch_id",
        new_column_name="bulk_action_batch_id",
        existing_type=postgresql.UUID(as_uuid=True),
        existing_nullable=True,
    )


def downgrade() -> None:
    op.alter_column(
        "bulk_action_logs",
        "bulk_action_batch_id",
        new_column_name="batch_id",
        existing_type=postgresql.UUID(as_uuid=True),
        existing_nullable=True,
    )

    op.drop_column("bulk_actions", "deduplicate_by")
    op.drop_column("bulk_actions", "s3_url")
    op.alter_column(
        "bulk_actions",
        "payload",
        existing_type=postgresql.JSONB(astext_type=sa.Text()),
        nullable=False,
    )
    op.drop_column("bulk_actions", "data_source")

    bind = op.get_bind()
    data_source_enum.drop(bind, checkfirst=True)
