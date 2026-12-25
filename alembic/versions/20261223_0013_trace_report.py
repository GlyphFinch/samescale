"""Single private workspace. Only reviewed projections are persisted."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "20261223_0013"
down_revision = "20261009_0012"


def upgrade() -> None:
    op.create_table(
        "v2_trace_report",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("origin", sa.String(64), index=True),
        sa.Column("source", sa.String(64), nullable=False),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires", sa.DateTime(timezone=True), index=True, nullable=False),
        sa.Column("report", JSONB, nullable=False),
    )


def downgrade() -> None:
    op.drop_table("v2_trace_report")
