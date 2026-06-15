"""google_auth_replace_username_password

Revision ID: a3e5d1f92b47
Revises: f7a1c3d82e91
Create Date: 2026-03-24 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a3e5d1f92b47'
down_revision: Union[str, None] = 'f7a1c3d82e91'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Add google_email (nullable initially for backfill)
    op.add_column('users', sa.Column('google_email', sa.String(length=255), nullable=True))

    # 2. Backfill: copy username to google_email for existing rows
    op.execute("UPDATE users SET google_email = username")

    # 3. Make google_email NOT NULL
    op.alter_column('users', 'google_email', nullable=False)

    # 4. Create unique constraint and index
    op.create_unique_constraint('uq_users_google_email', 'users', ['google_email'])
    op.create_index('ix_users_google_email', 'users', ['google_email'])

    # 5. Drop old columns
    conn = op.get_bind()
    result = conn.execute(sa.text(
        "SELECT 1 FROM pg_indexes WHERE indexname = 'ix_users_username'"
    ))
    if result.fetchone():
        op.drop_index('ix_users_username', table_name='users')
    op.drop_constraint('users_username_key', 'users', type_='unique')
    op.drop_column('users', 'username')
    op.drop_column('users', 'password_hash')


def downgrade() -> None:
    # Restore username and password_hash
    op.add_column('users', sa.Column('username', sa.String(length=100), nullable=True))
    op.add_column('users', sa.Column('password_hash', sa.String(length=255), nullable=True))

    # Backfill username from google_email
    op.execute("UPDATE users SET username = google_email, password_hash = 'migrated_no_password'")

    op.alter_column('users', 'username', nullable=False)
    op.alter_column('users', 'password_hash', nullable=False)
    op.create_unique_constraint('users_username_key', 'users', ['username'])
    op.create_index('ix_users_username', 'users', ['username'])

    # Drop google_email
    op.drop_index('ix_users_google_email', table_name='users')
    op.drop_constraint('uq_users_google_email', 'users', type_='unique')
    op.drop_column('users', 'google_email')
