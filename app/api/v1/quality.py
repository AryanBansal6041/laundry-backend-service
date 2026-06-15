import uuid
from datetime import date, datetime, time, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import require_agent_or_above
from app.db.database import get_db
from app.models.challan import Challan, ChallanDepartment, ChallanItem, ChallanType
from app.models.hotel import Hotel
from app.models.inventory import LiveInventoryBalance
from app.models.item import ItemsMaster
from app.models.user import User

router = APIRouter(prefix="/quality-control", tags=["Quality Control"])


@router.get("/damages")
async def get_damage_report(
    hotel_id: Optional[uuid.UUID] = Query(None),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    min_damage: int = Query(0, ge=0, description="Exclude items with net_damage below this threshold"),
    _current_user: User = Depends(require_agent_or_above),
    db: AsyncSession = Depends(get_db),
):
    challan_query = (
        select(
            Challan.hotel_id,
            Hotel.name.label("hotel_name"),
            ChallanItem.item_id,
            ItemsMaster.name.label("item_name"),
            func.sum(ChallanItem.applied_damage_delta).label("net_damage"),
        )
        .join(ChallanDepartment, ChallanItem.challan_dept_id == ChallanDepartment.id)
        .join(Challan, ChallanDepartment.challan_id == Challan.id)
        .join(Hotel, Challan.hotel_id == Hotel.id)
        .join(ItemsMaster, ChallanItem.item_id == ItemsMaster.id)
        .where(Challan.challan_type == ChallanType.DELIVERY)
    )

    if hotel_id:
        challan_query = challan_query.where(Challan.hotel_id == hotel_id)
    if start_date:
        challan_query = challan_query.where(
            Challan.entry_timestamp >= datetime.combine(start_date, time.min, tzinfo=timezone.utc)
        )
    if end_date:
        challan_query = challan_query.where(
            Challan.entry_timestamp <= datetime.combine(end_date, time.max, tzinfo=timezone.utc)
        )

    challan_query = challan_query.group_by(
        Challan.hotel_id, Hotel.name, ChallanItem.item_id, ItemsMaster.name
    )

    if min_damage > 0:
        challan_query = challan_query.having(
            func.sum(ChallanItem.applied_damage_delta) >= min_damage
        )

    result = await db.execute(challan_query)
    challan_rows = result.all()

    challan_damage = [
        {
            "hotel_id": str(row.hotel_id),
            "hotel_name": row.hotel_name,
            "item_id": str(row.item_id),
            "item_name": row.item_name,
            "net_damage": row.net_damage,
        }
        for row in challan_rows
    ]

    ledger_query = (
        select(
            LiveInventoryBalance.hotel_id,
            Hotel.name.label("hotel_name"),
            LiveInventoryBalance.item_id,
            ItemsMaster.name.label("item_name"),
            LiveInventoryBalance.total_damaged_by_laundry,
        )
        .join(Hotel, LiveInventoryBalance.hotel_id == Hotel.id)
        .join(ItemsMaster, LiveInventoryBalance.item_id == ItemsMaster.id)
        .where(LiveInventoryBalance.total_damaged_by_laundry > 0)
    )

    if hotel_id:
        ledger_query = ledger_query.where(LiveInventoryBalance.hotel_id == hotel_id)

    ledger_result = await db.execute(ledger_query)
    ledger_rows = ledger_result.all()

    all_time_totals = [
        {
            "hotel_id": str(row.hotel_id),
            "hotel_name": row.hotel_name,
            "item_id": str(row.item_id),
            "item_name": row.item_name,
            "total_damaged_by_laundry": row.total_damaged_by_laundry,
        }
        for row in ledger_rows
    ]

    return {
        "challan_damage_summary": challan_damage,
        "all_time_totals": all_time_totals,
    }
