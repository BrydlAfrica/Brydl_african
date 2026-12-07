"""Migration 27: Add recipient_id, target_role, and priority to feedback_threads for executive staff messaging.

Revision ID: d1e2f3a4b5c6
Revises: c1d2e3f4a5b6
Create Date: 2026-12-07 UTC
"""
from alembic import op
import sqlalchemy as sa


revision = "d1e2f3a4b5c6"
down_revision = "c1d2e3f4a5b6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("feedback_threads", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("recipient_id", sa.Integer(), nullable=True)
        )
        batch_op.add_column(
            sa.Column("target_role", sa.String(length=20), nullable=True)
        )
        batch_op.add_column(
            sa.Column("priority", sa.String(length=20), nullable=False, server_default="normal")
        )
        batch_op.create_foreign_key(
            "fk_feedback_threads_recipient_id_users", "users", ["recipient_id"], ["id"]
        )
        batch_op.create_index(
            "ix_feedback_threads_recipient_id", ["recipient_id"], unique=False
        )
        batch_op.create_index(
            "ix_feedback_threads_recipient_created", ["recipient_id", "created_at"], unique=False
        )
        batch_op.drop_constraint("ck_feedback_kind", type_="check")
        batch_op.create_check_constraint(
            "ck_feedback_kind",
            "kind IN ('feedback', 'broadcast', 'direct', 'announcement')",
        )
        batch_op.drop_constraint("ck_feedback_status", type_="check")
        batch_op.create_check_constraint(
            "ck_feedback_status",
            "status IN ('new', 'reviewed', 'resolved', 'open')",
        )


def downgrade() -> None:
    with op.batch_alter_table("feedback_threads", schema=None) as batch_op:
        batch_op.drop_constraint("ck_feedback_status", type_="check")
        batch_op.create_check_constraint(
            "ck_feedback_status",
            "status IN ('new', 'reviewed', 'resolved')",
        )
        batch_op.drop_constraint("ck_feedback_kind", type_="check")
        batch_op.create_check_constraint(
            "ck_feedback_kind",
            "kind IN ('feedback', 'broadcast')",
        )
        batch_op.drop_index("ix_feedback_threads_recipient_created")
        batch_op.drop_index("ix_feedback_threads_recipient_id")
        batch_op.drop_constraint("fk_feedback_threads_recipient_id_users", type_="foreignkey")
        batch_op.drop_column("priority")
        batch_op.drop_column("target_role")
        batch_op.drop_column("recipient_id")
