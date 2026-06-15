"""phase8_challan_refactor_billing_s3

Revision ID: e4bad29e0360
Revises: b2b1f3cb5a55
Create Date: 2026-03-10 13:59:13.010932

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = 'e4bad29e0360'
down_revision: Union[str, None] = 'b2b1f3cb5a55'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

challantype_enum = postgresql.ENUM('PICKUP', 'DELIVERY', name='challantype', create_type=False)
weightsource_enum = postgresql.ENUM('SOILED', 'CALCULATED', name='weightsource', create_type=False)


def upgrade() -> None:
    # Create enum types first
    op.execute("CREATE TYPE challantype AS ENUM ('PICKUP', 'DELIVERY')")
    op.execute("CREATE TYPE weightsource AS ENUM ('SOILED', 'CALCULATED')")

    # Delete existing data since schema is fundamentally different
    op.execute("DELETE FROM challan_items")
    op.execute("DELETE FROM challans")
    op.execute("DELETE FROM live_inventory_balance")

    # challan_items: replace pickup/delivery columns with unified qty/damaged_qty
    op.add_column('challan_items', sa.Column('qty', sa.Integer(), nullable=False, server_default='0'))
    op.add_column('challan_items', sa.Column('damaged_qty', sa.Integer(), nullable=False, server_default='0'))
    op.add_column('challan_items', sa.Column('applied_damage_delta', sa.Integer(), nullable=False, server_default='0'))
    op.drop_column('challan_items', 'pickup_damaged')
    op.drop_column('challan_items', 'delivery_qty')
    op.drop_column('challan_items', 'delivery_damaged')
    op.drop_column('challan_items', 'pickup_qty')

    # challans: add type, number, soiled_weight, image, edit audit; remove old weight columns
    op.add_column('challans', sa.Column('challan_type', challantype_enum, nullable=False, server_default='PICKUP'))
    op.add_column('challans', sa.Column('challan_number', sa.String(length=100), nullable=False, server_default='LEGACY'))
    op.add_column('challans', sa.Column('soiled_weight', sa.Numeric(precision=10, scale=2), nullable=True))
    op.add_column('challans', sa.Column('image_key', sa.String(length=500), nullable=True))
    op.add_column('challans', sa.Column('last_edited_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('challans', sa.Column('edited_by', sa.UUID(), nullable=True))
    op.create_unique_constraint('uq_challan_number_type_hotel', 'challans', ['challan_number', 'challan_type', 'hotel_id'])
    op.create_foreign_key('fk_challans_edited_by_users', 'challans', 'users', ['edited_by'], ['id'])
    op.drop_column('challans', 'total_weight_delivered')
    op.drop_column('challans', 'total_weight_picked')

    # Remove server defaults after migration
    op.alter_column('challans', 'challan_type', server_default=None)
    op.alter_column('challans', 'challan_number', server_default=None)

    # departments: add weight_source
    op.add_column('departments', sa.Column('weight_source', weightsource_enum, nullable=True))

    # dept_item_config: add calculated_weight
    op.add_column('dept_item_config', sa.Column('calculated_weight', sa.Numeric(precision=10, scale=4), nullable=True))


def downgrade() -> None:
    op.drop_column('dept_item_config', 'calculated_weight')
    op.drop_column('departments', 'weight_source')
    op.add_column('challans', sa.Column('total_weight_picked', sa.NUMERIC(precision=10, scale=2), autoincrement=False, nullable=True))
    op.add_column('challans', sa.Column('total_weight_delivered', sa.NUMERIC(precision=10, scale=2), autoincrement=False, nullable=True))
    op.drop_constraint('fk_challans_edited_by_users', 'challans', type_='foreignkey')
    op.drop_constraint('uq_challan_number_type_hotel', 'challans', type_='unique')
    op.drop_column('challans', 'edited_by')
    op.drop_column('challans', 'last_edited_at')
    op.drop_column('challans', 'image_key')
    op.drop_column('challans', 'soiled_weight')
    op.drop_column('challans', 'challan_number')
    op.drop_column('challans', 'challan_type')
    op.add_column('challan_items', sa.Column('pickup_qty', sa.INTEGER(), autoincrement=False, nullable=False, server_default='0'))
    op.add_column('challan_items', sa.Column('delivery_damaged', sa.INTEGER(), autoincrement=False, nullable=False, server_default='0'))
    op.add_column('challan_items', sa.Column('delivery_qty', sa.INTEGER(), autoincrement=False, nullable=False, server_default='0'))
    op.add_column('challan_items', sa.Column('pickup_damaged', sa.INTEGER(), autoincrement=False, nullable=False, server_default='0'))
    op.drop_column('challan_items', 'applied_damage_delta')
    op.drop_column('challan_items', 'damaged_qty')
    op.drop_column('challan_items', 'qty')
    op.execute("DROP TYPE IF EXISTS weightsource")
    op.execute("DROP TYPE IF EXISTS challantype")
