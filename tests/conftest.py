import uuid
from collections.abc import AsyncGenerator

import httpx
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import settings
from app.core.security import create_access_token
from app.db.base_class import Base
from app.db.database import get_db
from app.main import app
from app.models.agent_hotel import AgentHotelMapping
from app.models.department import BillingType, Department, WeightSource
from app.models.dept_item import DeptItemConfig
from app.models.hotel import Hotel
from app.models.item import ItemsMaster
from app.models.inventory import LiveInventoryBalance
from app.models.user import User, UserRole

TEST_DB_NAME = "laundrotrack_test"
TEST_DB_URL = settings.DATABASE_URL.rsplit("/", 1)[0] + f"/{TEST_DB_NAME}"


@pytest_asyncio.fixture(scope="session")
async def test_engine():
    admin_url = settings.DATABASE_URL.rsplit("/", 1)[0] + "/postgres"
    admin_engine = create_async_engine(admin_url, isolation_level="AUTOCOMMIT")
    async with admin_engine.connect() as conn:
        await conn.execute(text(f"DROP DATABASE IF EXISTS {TEST_DB_NAME}"))
        await conn.execute(text(f"CREATE DATABASE {TEST_DB_NAME}"))
    await admin_engine.dispose()

    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield engine

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture
async def db(test_engine):
    """Fresh session for seeding test data. Cleans up all rows after each test."""
    factory = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        yield session
        await session.rollback()
        for table in reversed(Base.metadata.sorted_tables):
            await session.execute(table.delete())
        await session.commit()


@pytest_asyncio.fixture
async def client(test_engine, db):
    """Async HTTP client — app gets independent sessions from the same test engine."""
    factory = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)

    async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as ac:
        yield ac

    app.dependency_overrides.clear()


# ── Seed helpers ──


async def seed_user(
    db: AsyncSession,
    google_email: str = "testuser@gmail.com",
    role: UserRole = UserRole.SUPER_ADMIN,
    hotel_id: uuid.UUID | None = None,
    is_active: bool = True,
) -> User:
    user = User(
        google_email=google_email.lower(),
        role=role,
        hotel_id=hotel_id,
        is_active=is_active,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def seed_hotel(
    db: AsyncSession,
    name: str = "Test Hotel",
    address: str = "123 Test St",
) -> Hotel:
    hotel = Hotel(name=name, address=address)
    db.add(hotel)
    await db.commit()
    await db.refresh(hotel)
    return hotel


async def seed_mapping(
    db: AsyncSession,
    agent_id: uuid.UUID,
    hotel_id: uuid.UUID,
) -> AgentHotelMapping:
    mapping = AgentHotelMapping(agent_id=agent_id, hotel_id=hotel_id)
    db.add(mapping)
    await db.commit()
    await db.refresh(mapping)
    return mapping


async def seed_department(
    db: AsyncSession,
    hotel_id: uuid.UUID,
    name: str = "Housekeeping",
    billing_type: BillingType = BillingType.WEIGHT,
    price_per_kg: float | None = 2.00,
    weight_source: WeightSource | None = WeightSource.SOILED,
) -> Department:
    dept = Department(
        hotel_id=hotel_id,
        name=name,
        billing_type=billing_type,
        price_per_kg=price_per_kg,
        weight_source=weight_source,
    )
    db.add(dept)
    await db.commit()
    await db.refresh(dept)
    return dept


async def seed_item(
    db: AsyncSession,
    name: str = "Bedsheet",
) -> ItemsMaster:
    item = ItemsMaster(name=name)
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return item


async def seed_dept_item_link(
    db: AsyncSession,
    dept_id: uuid.UUID,
    item_id: uuid.UUID,
    price_per_piece: float | None = None,
    calculated_weight: float | None = None,
) -> DeptItemConfig:
    link = DeptItemConfig(
        dept_id=dept_id,
        item_id=item_id,
        price_per_piece=price_per_piece,
        calculated_weight=calculated_weight,
    )
    db.add(link)
    await db.commit()
    await db.refresh(link)
    return link


async def seed_inventory(
    db: AsyncSession,
    hotel_id: uuid.UUID,
    dept_id: uuid.UUID,
    item_id: uuid.UUID,
    qty_in_laundry: int = 0,
    total_damaged_by_laundry: int = 0,
) -> LiveInventoryBalance:
    inv = LiveInventoryBalance(
        hotel_id=hotel_id,
        dept_id=dept_id,
        item_id=item_id,
        qty_in_laundry=qty_in_laundry,
        total_damaged_by_laundry=total_damaged_by_laundry,
    )
    db.add(inv)
    await db.commit()
    await db.refresh(inv)
    return inv


def auth_header(user: User) -> dict[str, str]:
    token = create_access_token({
        "sub": str(user.id),
        "role": user.role.value,
        "hotel_id": str(user.hotel_id) if user.hotel_id else None,
    })
    return {"Authorization": f"Bearer {token}"}
