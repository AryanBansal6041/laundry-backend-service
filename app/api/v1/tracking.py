import uuid
from collections import defaultdict

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import scoped_hotel_id
from app.db.database import get_db
from app.models.department import Department
from app.models.dept_item import DeptItemConfig
from app.models.inventory import LiveInventoryBalance
from app.models.item import ItemsMaster

router = APIRouter(prefix="/live-tracking", tags=["Live Tracking"])


@router.get("/hotel/{hotel_id}")
async def get_live_tracking(
    hotel_id: uuid.UUID = Depends(scoped_hotel_id),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(
            LiveInventoryBalance,
            Department.name.label("dept_name"),
            ItemsMaster.name.label("item_name"),
            DeptItemConfig.calculated_weight,
        )
        .join(Department, LiveInventoryBalance.dept_id == Department.id)
        .join(ItemsMaster, LiveInventoryBalance.item_id == ItemsMaster.id)
        .outerjoin(DeptItemConfig, (
            (DeptItemConfig.dept_id == LiveInventoryBalance.dept_id)
            & (DeptItemConfig.item_id == LiveInventoryBalance.item_id)
        ))
        .where(
            LiveInventoryBalance.hotel_id == hotel_id,
            LiveInventoryBalance.qty_in_laundry > 0,
        )
    )
    rows = result.all()

    grouped: dict[str, list] = defaultdict(list)
    dept_weights: dict[str, float] = defaultdict(float)

    for balance, dept_name, item_name, calculated_weight in rows:
        weight_kg = float(balance.qty_in_laundry * calculated_weight) if calculated_weight else 0.0
        grouped[dept_name].append({
            "item_name": item_name,
            "qty_in_laundry": balance.qty_in_laundry,
            "total_damaged_by_laundry": balance.total_damaged_by_laundry,
            "weight_kg": weight_kg,
        })
        dept_weights[dept_name] += weight_kg

    return {
        "hotel_id": str(hotel_id),
        "departments": [
            {
                "dept_name": dept_name,
                "total_weight_kg": dept_weights[dept_name],
                "items": items,
            }
            for dept_name, items in grouped.items()
        ],
    }
