"""multi_dept_challans_fresh_weight

Revision ID: f7a1c3d82e91
Revises: e4bad29e0360
Create Date: 2026-03-01 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = 'f7a1c3d82e91'
down_revision: Union[str, None] = 'e4bad29e0360'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Add FRESH to weightsource enum
    op.execute("ALTER TYPE weightsource ADD VALUE IF NOT EXISTS 'FRESH'")

    # 2. Create challan_departments table
    op.create_table(
        'challan_departments',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False, server_default=sa.text('gen_random_uuid()')),
        sa.Column('challan_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('dept_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('soiled_weight', sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column('fresh_weight', sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['challan_id'], ['challans.id'], name='fk_challan_dept_challan'),
        sa.ForeignKeyConstraint(['dept_id'], ['departments.id'], name='fk_challan_dept_dept'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('challan_id', 'dept_id', name='uq_challan_dept'),
    )

    # 3. Migrate existing data: create a ChallanDepartment row for each Challan
    op.execute("""
        INSERT INTO challan_departments (id, challan_id, dept_id, soiled_weight, created_at, updated_at)
        SELECT gen_random_uuid(), id, dept_id, soiled_weight, created_at, updated_at
        FROM challans
    """)

    # 4. Add challan_dept_id column to challan_items (nullable initially)
    op.add_column('challan_items', sa.Column(
        'challan_dept_id', postgresql.UUID(as_uuid=True), nullable=True
    ))

    # 5. Populate challan_dept_id from the newly created challan_departments rows
    op.execute("""
        UPDATE challan_items ci
        SET challan_dept_id = cd.id
        FROM challan_departments cd
        WHERE cd.challan_id = ci.challan_id
    """)

    # 6. Make challan_dept_id NOT NULL and add FK
    op.alter_column('challan_items', 'challan_dept_id', nullable=False)
    op.create_foreign_key(
        'fk_challan_item_challan_dept',
        'challan_items', 'challan_departments',
        ['challan_dept_id'], ['id']
    )

    # 7. Drop old challan_id FK and column from challan_items
    op.drop_constraint('challan_items_challan_id_fkey', 'challan_items', type_='foreignkey')
    op.drop_column('challan_items', 'challan_id')

    # 8. Drop dept_id and soiled_weight from challans
    op.drop_constraint('challans_dept_id_fkey', 'challans', type_='foreignkey')
    op.drop_column('challans', 'dept_id')
    op.drop_column('challans', 'soiled_weight')


def downgrade() -> None:
    # Re-add dept_id and soiled_weight to challans
    op.add_column('challans', sa.Column('dept_id', postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column('challans', sa.Column('soiled_weight', sa.Numeric(precision=10, scale=2), nullable=True))

    # Populate from challan_departments (take the first department per challan)
    op.execute("""
        UPDATE challans c
        SET dept_id = cd.dept_id, soiled_weight = cd.soiled_weight
        FROM (
            SELECT DISTINCT ON (challan_id) challan_id, dept_id, soiled_weight
            FROM challan_departments
            ORDER BY challan_id, created_at ASC
        ) cd
        WHERE c.id = cd.challan_id
    """)

    op.alter_column('challans', 'dept_id', nullable=False)
    op.create_foreign_key('challans_dept_id_fkey', 'challans', 'departments', ['dept_id'], ['id'])

    # Re-add challan_id to challan_items
    op.add_column('challan_items', sa.Column('challan_id', postgresql.UUID(as_uuid=True), nullable=True))

    # Populate challan_id from challan_departments
    op.execute("""
        UPDATE challan_items ci
        SET challan_id = cd.challan_id
        FROM challan_departments cd
        WHERE cd.id = ci.challan_dept_id
    """)

    op.alter_column('challan_items', 'challan_id', nullable=False)
    op.create_foreign_key('challan_items_challan_id_fkey', 'challan_items', 'challans', ['challan_id'], ['id'])

    # Drop challan_dept_id from challan_items
    op.drop_constraint('fk_challan_item_challan_dept', 'challan_items', type_='foreignkey')
    op.drop_column('challan_items', 'challan_dept_id')

    # Drop challan_departments table
    op.drop_table('challan_departments')

    # Note: cannot remove FRESH from weightsource enum in PostgreSQL without recreation
