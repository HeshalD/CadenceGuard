"""mobile sessions

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-07

Roadmap R5. A refresh token now records which kind of client it was issued to (`web`: httpOnly cookie,
`mobile`: the app's secure storage, sent in the request body) and, for phones, the device's name so people can
see and remove their signed-in devices. Existing rows are web sessions.
"""
from alembic import op
import sqlalchemy as sa


revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("refresh_tokens", sa.Column("client", sa.String(length=10), server_default="web", nullable=False))
    op.add_column("refresh_tokens", sa.Column("device_name", sa.String(length=100), nullable=True))
    op.create_check_constraint(op.f("ck_refresh_tokens_client_valid"), "refresh_tokens", "client IN ('web', 'mobile')")


def downgrade() -> None:
    op.drop_constraint(op.f("ck_refresh_tokens_client_valid"), "refresh_tokens", type_="check")
    op.drop_column("refresh_tokens", "device_name")
    op.drop_column("refresh_tokens", "client")
