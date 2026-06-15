"""add_display_name_to_users

Revision ID: c8f2e4a19d63
Revises: a3e5d1f92b47
Create Date: 2026-04-04 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c8f2e4a19d63'
down_revision: Union[str, None] = 'a3e5d1f92b47'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('users', sa.Column('display_name', sa.String(length=200), nullable=True))


def downgrade() -> None:
    op.drop_column('users', 'display_name')
