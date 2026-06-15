import uuid
from collections import defaultdict

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_user, require_super_admin, scoped_hotel_id
from app.db.database import get_db
from app.models.challan import Challan, ChallanDepartment, ChallanType
from app.models.department import Department
from app.models.dept_item import DeptItemConfig
from app.models.hotel import Hotel
from app.models.inventory import LiveInventoryBalance
from app.models.item import ItemsMaster
from app.models.user import User

router = APIRouter(prefix="/dashboards", tags=["Dashboards"])


@router.get("/super-admin")
async def super_admin_dashboard(
    _current_user: User = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
):
    total_items_result = await db.execute(
        select(func.coalesce(func.sum(LiveInventoryBalance.qty_in_laundry), 0))
    )
    total_items_in_laundry = total_items_result.scalar()

    weight_result = await db.execute(
        select(
            func.coalesce(
                func.sum(
                    LiveInventoryBalance.qty_in_laundry * DeptItemConfig.calculated_weight
                ),
                0,
            )
        )
        .join(DeptItemConfig, (
            (DeptItemConfig.dept_id == LiveInventoryBalance.dept_id)
            & (DeptItemConfig.item_id == LiveInventoryBalance.item_id)
        ))
    )
    total_weight_in_laundry_kg = float(weight_result.scalar() or 0)

    hotel_count_result = await db.execute(select(func.count(Hotel.id)))
    total_hotels = hotel_count_result.scalar()

    recent_result = await db.execute(
        select(
            Challan.id,
            Challan.challan_number,
            Challan.challan_type,
            Challan.entry_timestamp,
            Hotel.name.label("hotel_name"),
            func.coalesce(User.display_name, User.google_email).label("agent_name"),
        )
        .join(Hotel, Challan.hotel_id == Hotel.id)
        .join(User, Challan.agent_id == User.id)
        .order_by(Challan.entry_timestamp.desc())
        .limit(10)
    )
    recent_challans = [
        {
            "challan_id": str(row.id),
            "challan_number": row.challan_number,
            "challan_type": row.challan_type.value,
            "hotel_name": row.hotel_name,
            "agent_name": row.agent_name,
            "entry_timestamp": row.entry_timestamp.isoformat(),
        }
        for row in recent_result.all()
    ]

    return {
        "total_items_in_laundry": total_items_in_laundry,
        "total_weight_in_laundry_kg": total_weight_in_laundry_kg,
        "total_hotels": total_hotels,
        "recent_challans": recent_challans,
    }


@router.get("/hotel-admin/{hotel_id}")
async def hotel_admin_dashboard(
    hotel_id: uuid.UUID = Depends(scoped_hotel_id),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # --- Live inventory summary ---
    inv_result = await db.execute(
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
    inv_rows = inv_result.all()
    grouped: dict[str, list] = defaultdict(list)
    dept_weights: dict[str, float] = defaultdict(float)
    total_items = 0
    total_weight = 0.0

    for balance, dept_name, item_name, calculated_weight in inv_rows:
        weight_kg = float(balance.qty_in_laundry * calculated_weight) if calculated_weight else 0.0
        grouped[dept_name].append({
            "item_name": item_name,
            "qty_in_laundry": balance.qty_in_laundry,
            "total_damaged_by_laundry": balance.total_damaged_by_laundry,
            "weight_kg": weight_kg,
        })
        dept_weights[dept_name] += weight_kg
        total_items += balance.qty_in_laundry
        total_weight += weight_kg

    live_tracking = {
        "total_items_in_laundry": total_items,
        "total_weight_in_laundry_kg": total_weight,
        "departments": [
            {
                "dept_name": dept_name,
                "total_weight_kg": dept_weights[dept_name],
                "items": items,
            }
            for dept_name, items in grouped.items()
        ],
    }

    # --- Recent challans for this hotel ---
    recent_result = await db.execute(
        select(
            Challan.id,
            Challan.challan_number,
            Challan.challan_type,
            Challan.entry_timestamp,
            func.coalesce(User.display_name, User.google_email).label("agent_name"),
        )
        .join(User, Challan.agent_id == User.id)
        .where(Challan.hotel_id == hotel_id)
        .order_by(Challan.entry_timestamp.desc())
        .limit(10)
    )
    recent_challans = [
        {
            "challan_id": str(row.id),
            "challan_number": row.challan_number,
            "challan_type": row.challan_type.value,
            "agent_name": row.agent_name,
            "entry_timestamp": row.entry_timestamp.isoformat(),
        }
        for row in recent_result.all()
    ]

    # --- Pending deliveries ---
    delivered_numbers = (
        select(Challan.challan_number)
        .where(
            Challan.hotel_id == hotel_id,
            Challan.challan_type == ChallanType.DELIVERY,
        )
    )
    pending_result = await db.execute(
        select(
            Challan.id,
            Challan.challan_number,
            Challan.entry_timestamp,
            func.coalesce(User.display_name, User.google_email).label("agent_name"),
        )
        .join(User, Challan.agent_id == User.id)
        .where(
            Challan.hotel_id == hotel_id,
            Challan.challan_type == ChallanType.PICKUP,
            Challan.challan_number.notin_(delivered_numbers),
        )
        .order_by(Challan.entry_timestamp.desc())
    )
    pending_deliveries = [
        {
            "challan_id": str(row.id),
            "challan_number": row.challan_number,
            "agent_name": row.agent_name,
            "entry_timestamp": row.entry_timestamp.isoformat(),
        }
        for row in pending_result.all()
    ]

    return {
        "hotel_id": str(hotel_id),
        "live_tracking": live_tracking,
        "recent_challans": recent_challans,
        "pending_deliveries_count": len(pending_deliveries),
        "pending_deliveries": pending_deliveries,
    }
