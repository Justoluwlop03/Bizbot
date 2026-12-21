"""voice notes: audio_url on messages

Revision ID: b7c1d2e3f4a5
Revises: ea3baca94fb8
Create Date: 2026-12-19
"""
import sqlalchemy as sa
from alembic import op

revision = "b7c1d2e3f4a5"
down_revision = "ea3baca94fb8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("messages") as b:
        b.add_column(sa.Column("audio_url", sa.String(length=500), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("messages") as b:
        b.drop_column("audio_url")
