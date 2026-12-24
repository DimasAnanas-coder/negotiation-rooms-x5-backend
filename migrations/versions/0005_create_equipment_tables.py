"""create equipment tables

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op


revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "equipment",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.CheckConstraint("name ~ '[^[:space:]]'", name="ck_equipment_name_not_blank"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", name="uq_equipment_name"),
    )
    op.create_table(
        "resource_equipment",
        sa.Column("resource_id", sa.BigInteger(), nullable=False),
        sa.Column("equipment_id", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(["resource_id"], ["resources.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["equipment_id"], ["equipment.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("resource_id", "equipment_id"),
    )
    op.create_index(
        "ix_resource_equipment_equipment_resource",
        "resource_equipment",
        ["equipment_id", "resource_id"],
    )


def downgrade() -> None:
    op.drop_table("resource_equipment")
    op.drop_table("equipment")
