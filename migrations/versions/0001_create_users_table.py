"""create users table

Revision ID: 0001
Revises: None
Create Date: 2026-12-21 20:37:16.067805
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0001"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("username", sa.String(length=64), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column(
            "role",
            sa.Enum(
                "employee",
                "admin",
                name="ck_users_role",
                native_enum=False,
                create_constraint=True,
            ),
            server_default="employee",
            nullable=False,
        ),
        sa.CheckConstraint("char_length(username) > 0", name="ck_users_username_not_empty"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("username", name="uq_users_username"),
    )


def downgrade() -> None:
    op.drop_table("users")
