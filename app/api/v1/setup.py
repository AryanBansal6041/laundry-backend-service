import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import require_hotel_admin, scoped_hotel_id
from app.db.database import get_db
from app.models.department import Department
from app.models.dept_item import DeptItemConfig
from app.models.item import ItemsMaster
from app.models.user import User
from app.schemas.setup import (
    DepartmentCreateRequest,
    DepartmentResponse,
    DeptItemLinkRequest,
    DeptItemLinkResponse,
    FormSchemaDepartment,
    FormSchemaItem,
    FormSchemaResponse,
    ItemCreateRequest,
    ItemResponse,
)

router = APIRouter(prefix="/setup", tags=["Setup"])


@router.post(
    "/hotels/{hotel_id}/departments",
    response_model=DepartmentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_department(
    body: DepartmentCreateRequest,
    hotel_id: uuid.UUID = Depends(scoped_hotel_id),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_hotel_admin),
):
    dept = Department(
        hotel_id=hotel_id,
        name=body.name,
        billing_type=body.billing_type,
        price_per_kg=body.price_per_kg,
        weight_source=body.weight_source,
    )
    db.add(dept)
    await db.commit()
    await db.refresh(dept)
    return dept


@router.post("/items", response_model=ItemResponse, status_code=status.HTTP_201_CREATED)
async def create_item(
    body: ItemCreateRequest,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_hotel_admin),
):
    existing = await db.execute(select(ItemsMaster).where(ItemsMaster.name == body.name))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Item already exists")

    item = ItemsMaster(name=body.name)
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return item


@router.get("/items", response_model=list[ItemResponse])
async def list_items(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_hotel_admin),
):
    query = select(ItemsMaster).order_by(ItemsMaster.name)
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    return result.scalars().all()


@router.post(
    "/departments/{dept_id}/items",
    response_model=DeptItemLinkResponse,
    status_code=status.HTTP_201_CREATED,
)
async def link_item_to_department(
    dept_id: uuid.UUID,
    body: DeptItemLinkRequest,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_hotel_admin),
):
    dept = await db.get(Department, dept_id)
    if not dept:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found")

    item = await db.get(ItemsMaster, body.item_id)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")

    existing = await db.execute(
        select(DeptItemConfig).where(
            DeptItemConfig.dept_id == dept_id,
            DeptItemConfig.item_id == body.item_id,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Item already linked to department")

    link = DeptItemConfig(
        dept_id=dept_id,
        item_id=body.item_id,
        price_per_piece=body.price_per_piece,
        calculated_weight=body.calculated_weight,
    )
    db.add(link)
    await db.commit()
    await db.refresh(link)
    return link


@router.get(
    "/hotels/{hotel_id}/form-schema",
    response_model=FormSchemaResponse,
)
async def get_form_schema(
    hotel_id: uuid.UUID = Depends(scoped_hotel_id),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_hotel_admin),
):
    depts_result = await db.execute(
        select(Department)
        .where(Department.hotel_id == hotel_id)
        .order_by(Department.name)
    )
    departments = depts_result.scalars().all()

    dept_schemas = []
    for dept in departments:
        links_result = await db.execute(
            select(DeptItemConfig, ItemsMaster)
            .join(ItemsMaster, DeptItemConfig.item_id == ItemsMaster.id)
            .where(DeptItemConfig.dept_id == dept.id)
            .order_by(ItemsMaster.name)
        )
        items = [
            FormSchemaItem(
                item_id=item.id,
                name=item.name,
                price_per_piece=link.price_per_piece,
                calculated_weight=link.calculated_weight,
            )
            for link, item in links_result.all()
        ]
        dept_schemas.append(
            FormSchemaDepartment(
                dept_id=dept.id,
                name=dept.name,
                billing_type=dept.billing_type,
                price_per_kg=dept.price_per_kg,
                weight_source=dept.weight_source,
                items=items,
            )
        )

    return FormSchemaResponse(hotel_id=hotel_id, departments=dept_schemas)
