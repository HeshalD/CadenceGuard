"""pumps and alert rules

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-06

Roadmap R2. `pumps` gets its real columns (it replaces the id-only placeholder from 0001, which was never
used) and `alert_rules` is new. The alerts and notifications placeholders stay until R3.

Replacing the placeholder is a drop + create, so the upgrade REFUSES to run if `pumps` contains any rows:
it will never silently delete data.
"""
from alembic import op
import sqlalchemy as sa


revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    existing = bind.execute(sa.text("SELECT count(*) FROM pumps")).scalar()
    if existing:
        raise RuntimeError(
            f"pumps already has {existing} row(s); this migration replaces the empty placeholder table "
            "and will not drop data. Migrate the rows by hand first."
        )
    op.drop_table("pumps")

    op.create_table(
        "pumps",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("pump_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("site", sa.String(length=100), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("pump_id ~ '^[A-Za-z0-9_-]{1,64}$'", name=op.f("ck_pumps_pump_id_format")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pumps")),
        sa.UniqueConstraint("pump_id", name=op.f("uq_pumps_pump_id")),
    )

    op.create_table(
        "alert_rules",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("pump_id", sa.Uuid(), nullable=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("kind", sa.String(length=20), server_default="threshold", nullable=False),
        sa.Column("measurement", sa.String(length=20), nullable=False),
        sa.Column("field", sa.String(length=64), nullable=False),
        sa.Column("agg", sa.String(length=10), server_default="last", nullable=False),
        sa.Column("window_s", sa.Integer(), server_default="300", nullable=False),
        sa.Column("op", sa.String(length=5), nullable=False),
        sa.Column("threshold", sa.Float(), nullable=False),
        sa.Column("severity", sa.String(length=10), server_default="warning", nullable=False),
        sa.Column("for_s", sa.Integer(), server_default="0", nullable=False),
        sa.Column("cooldown_s", sa.Integer(), server_default="900", nullable=False),
        sa.Column("is_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("kind IN ('threshold', 'ml_score')", name=op.f("ck_alert_rules_kind_valid")),
        sa.CheckConstraint(
            "measurement IN ('mech', 'water', 'fused_features')", name=op.f("ck_alert_rules_measurement_valid")
        ),
        sa.CheckConstraint("op IN ('gt', 'gte', 'lt', 'lte')", name=op.f("ck_alert_rules_op_valid")),
        sa.CheckConstraint("agg IN ('last', 'mean', 'min', 'max')", name=op.f("ck_alert_rules_agg_valid")),
        sa.CheckConstraint(
            "severity IN ('info', 'warning', 'critical')", name=op.f("ck_alert_rules_severity_valid")
        ),
        sa.CheckConstraint("window_s BETWEEN 10 AND 86400", name=op.f("ck_alert_rules_window_range")),
        sa.CheckConstraint("for_s BETWEEN 0 AND 86400", name=op.f("ck_alert_rules_for_range")),
        sa.CheckConstraint("cooldown_s BETWEEN 0 AND 604800", name=op.f("ck_alert_rules_cooldown_range")),
        sa.CheckConstraint("field ~ '^[A-Za-z0-9_-]{1,64}$'", name=op.f("ck_alert_rules_field_format")),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_alert_rules_created_by_users"), ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["pump_id"], ["pumps.id"], name=op.f("fk_alert_rules_pump_id_pumps"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_alert_rules")),
    )
    op.create_index(op.f("ix_alert_rules_pump_id"), "alert_rules", ["pump_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_alert_rules_pump_id"), table_name="alert_rules")
    op.drop_table("alert_rules")
    op.drop_table("pumps")
    op.create_table(
        "pumps",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pumps")),
    )
