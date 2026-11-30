"""Migration 26: Add applicant assessment attempts tracking, disqualification and appeals subsystem.

Revision ID: c1d2e3f4a5b6
Revises: b1c2d3e4f5a6
Create Date: 2026-11-25 UTC
"""
from alembic import op
import sqlalchemy as sa


revision = "c1d2e3f4a5b6"
down_revision = "b1c2d3e4f5a6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("applicants", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("test_attempts_count", sa.Integer(), nullable=False, server_default="0")
        )
        batch_op.add_column(
            sa.Column("extra_attempts_authorized", sa.Integer(), nullable=False, server_default="0")
        )
        batch_op.add_column(
            sa.Column("test_attempts_json", sa.Text(), nullable=True)
        )
        batch_op.add_column(
            sa.Column("is_disqualified", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.add_column(
            sa.Column("disqualified_at", sa.DateTime(), nullable=True)
        )
        batch_op.add_column(
            sa.Column("disqualification_reason", sa.Text(), nullable=True)
        )
        batch_op.add_column(
            sa.Column("appeal_status", sa.String(length=20), nullable=False, server_default="none")
        )
        batch_op.add_column(
            sa.Column("appeal_notes", sa.Text(), nullable=True)
        )
        batch_op.add_column(
            sa.Column("appeal_submitted_at", sa.DateTime(), nullable=True)
        )
        batch_op.add_column(
            sa.Column("appeal_reviewed_by", sa.Integer(), nullable=True)
        )
        batch_op.add_column(
            sa.Column("appeal_reviewed_at", sa.DateTime(), nullable=True)
        )
        batch_op.add_column(
            sa.Column("appeal_decision_notes", sa.Text(), nullable=True)
        )
        batch_op.create_foreign_key(
            "fk_applicants_appeal_reviewed_by_users", "users", ["appeal_reviewed_by"], ["id"]
        )
        batch_op.create_index(
            "ix_applicants_disqualified", ["is_disqualified"], unique=False
        )
        batch_op.create_index(
            "ix_applicants_appeal_status", ["appeal_status"], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table("applicants", schema=None) as batch_op:
        batch_op.drop_index("ix_applicants_appeal_status")
        batch_op.drop_index("ix_applicants_disqualified")
        batch_op.drop_constraint("fk_applicants_appeal_reviewed_by_users", type_="foreignkey")
        batch_op.drop_column("appeal_decision_notes")
        batch_op.drop_column("appeal_reviewed_at")
        batch_op.drop_column("appeal_reviewed_by")
        batch_op.drop_column("appeal_submitted_at")
        batch_op.drop_column("appeal_notes")
        batch_op.drop_column("appeal_status")
        batch_op.drop_column("disqualification_reason")
        batch_op.drop_column("disqualified_at")
        batch_op.drop_column("is_disqualified")
        batch_op.drop_column("extra_attempts_authorized")
        batch_op.drop_column("test_attempts_json")
        batch_op.drop_column("test_attempts_count")
