"""
End-to-End Business Flow Test

Simulates the full lifecycle of the laundry business from an empty DB to
daily operations. Tests run in file order and share state via a module-level
dict so data persists across all 9 phases.

Multi-department challans are used throughout — Grand CN-001 covers both
Housekeeping and Restaurant in a single challan to verify the feature.

Run with:
    pytest tests/test_e2e_business_flow.py -v -s
"""

import uuid
from collections.abc import AsyncGenerator
from datetime import date

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.core.security import create_access_token
from app.db.base_class import Base
from app.db.database import get_db
from app.main import app
from app.models.user import User, UserRole
from tests.db_inspector import print_tables

pytestmark = pytest.mark.asyncio(loop_scope="session")

# ── Config ─────────────────────────────────────────────────────────────────

E2E_DB_NAME = "laundrotrack_e2e"
E2E_DB_URL = settings.DATABASE_URL.rsplit("/", 1)[0] + f"/{E2E_DB_NAME}"

STATE: dict = {}


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


# ── Module-scoped fixtures (no per-test cleanup) ──────────────────────────


@pytest_asyncio.fixture(scope="module")
async def e2e_engine():
    admin_url = settings.DATABASE_URL.rsplit("/", 1)[0] + "/postgres"
    admin_engine = create_async_engine(admin_url, isolation_level="AUTOCOMMIT")
    async with admin_engine.connect() as conn:
        await conn.execute(text(f"DROP DATABASE IF EXISTS {E2E_DB_NAME}"))
        await conn.execute(text(f"CREATE DATABASE {E2E_DB_NAME}"))
    await admin_engine.dispose()

    engine = create_async_engine(E2E_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield engine

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture(scope="module")
async def e2e_client(e2e_engine):
    factory = async_sessionmaker(
        e2e_engine, class_=AsyncSession, expire_on_commit=False
    )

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


# ═══════════════════════════════════════════════════════════════════════════
# PHASE 1: Seed Super Admin
# ═══════════════════════════════════════════════════════════════════════════


async def test_phase_01_seed_super_admin(e2e_engine, e2e_client):
    factory = async_sessionmaker(
        e2e_engine, class_=AsyncSession, expire_on_commit=False
    )
    async with factory() as session:
        user = User(
            google_email="superadmin@laundrotrack.com",
            role=UserRole.SUPER_ADMIN,
            is_active=True,
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
        STATE["sa_user_id"] = str(user.id)

    STATE["sa_token"] = create_access_token({
        "sub": STATE["sa_user_id"],
        "role": "SUPER_ADMIN",
        "hotel_id": None,
    })

    resp = await e2e_client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"

    await print_tables(e2e_engine, ["users"])


# ═══════════════════════════════════════════════════════════════════════════
# PHASE 2: Create Hotels, Users, Mappings
# ═══════════════════════════════════════════════════════════════════════════


async def test_phase_02a_create_hotels(e2e_engine, e2e_client):
    sa = _auth(STATE["sa_token"])

    resp = await e2e_client.post(
        "/api/v1/admin/hotels",
        json={
            "name": "Hotel Sunrise",
            "address": "123 Beach Road, Goa",
            "contact_number": "9876543210",
        },
        headers=sa,
    )
    assert resp.status_code == 201
    STATE["sunrise_id"] = resp.json()["id"]

    resp = await e2e_client.post(
        "/api/v1/admin/hotels",
        json={
            "name": "Hotel Grand",
            "address": "456 MG Road, Mumbai",
            "contact_number": "9876543211",
        },
        headers=sa,
    )
    assert resp.status_code == 201
    STATE["grand_id"] = resp.json()["id"]

    resp = await e2e_client.get("/api/v1/admin/hotels", headers=sa)
    assert resp.status_code == 200
    assert len(resp.json()) == 2

    await print_tables(e2e_engine, ["hotels"])


async def test_phase_02b_create_users_and_mappings(e2e_engine, e2e_client):
    sa = _auth(STATE["sa_token"])

    users_to_create = [
        {
            "body": {
                "google_email": "admin_sunrise@hotel.com",
                "role": "HOTEL_ADMIN",
                "hotel_id": STATE["sunrise_id"],
            },
            "state_key": "sunrise_admin_id",
            "token_key": "sunrise_admin_token",
        },
        {
            "body": {
                "google_email": "admin_grand@hotel.com",
                "role": "HOTEL_ADMIN",
                "hotel_id": STATE["grand_id"],
            },
            "state_key": "grand_admin_id",
            "token_key": "grand_admin_token",
        },
        {
            "body": {
                "google_email": "agent_sunrise@hotel.com",
                "role": "SERVICE_AGENT",
                "phone": "9000000001",
            },
            "state_key": "sunrise_agent_id",
            "token_key": "sunrise_agent_token",
        },
        {
            "body": {
                "google_email": "agent_grand@hotel.com",
                "role": "SERVICE_AGENT",
                "phone": "9000000002",
            },
            "state_key": "grand_agent_id",
            "token_key": "grand_agent_token",
        },
    ]

    for u in users_to_create:
        resp = await e2e_client.post(
            "/api/v1/admin/users", json=u["body"], headers=sa
        )
        assert resp.status_code == 201, f"Failed creating {u['body']['google_email']}: {resp.text}"
        STATE[u["state_key"]] = resp.json()["id"]
        STATE[u["token_key"]] = create_access_token({
            "sub": resp.json()["id"],
            "role": u["body"]["role"],
            "hotel_id": u["body"].get("hotel_id"),
        })

    for agent_key, hotel_key in [
        ("sunrise_agent_id", "sunrise_id"),
        ("grand_agent_id", "grand_id"),
    ]:
        resp = await e2e_client.post(
            "/api/v1/admin/mappings",
            json={"agent_id": STATE[agent_key], "hotel_id": STATE[hotel_key]},
            headers=sa,
        )
        assert resp.status_code == 201

    await print_tables(e2e_engine, ["users", "agent_hotel_mappings"])


# ═══════════════════════════════════════════════════════════════════════════
# PHASE 3: Configure Departments, Items, Links
# ═══════════════════════════════════════════════════════════════════════════


async def test_phase_03a_departments(e2e_engine, e2e_client):
    sunrise_admin = _auth(STATE["sunrise_admin_token"])
    grand_admin = _auth(STATE["grand_admin_token"])

    resp = await e2e_client.post(
        f"/api/v1/setup/hotels/{STATE['sunrise_id']}/departments",
        json={
            "name": "Housekeeping",
            "billing_type": "WEIGHT",
            "price_per_kg": 3.00,
            "weight_source": "SOILED",
        },
        headers=sunrise_admin,
    )
    assert resp.status_code == 201
    STATE["sunrise_hk_dept"] = resp.json()["id"]

    # Tenant scoping: Sunrise admin cannot create dept in Grand
    resp = await e2e_client.post(
        f"/api/v1/setup/hotels/{STATE['grand_id']}/departments",
        json={"name": "Illegal", "billing_type": "WEIGHT", "price_per_kg": 1.00},
        headers=sunrise_admin,
    )
    assert resp.status_code == 403

    resp = await e2e_client.post(
        f"/api/v1/setup/hotels/{STATE['grand_id']}/departments",
        json={
            "name": "Housekeeping",
            "billing_type": "WEIGHT",
            "price_per_kg": 2.50,
            "weight_source": "CALCULATED",
        },
        headers=grand_admin,
    )
    assert resp.status_code == 201
    STATE["grand_hk_dept"] = resp.json()["id"]

    resp = await e2e_client.post(
        f"/api/v1/setup/hotels/{STATE['grand_id']}/departments",
        json={"name": "Restaurant", "billing_type": "PIECE"},
        headers=grand_admin,
    )
    assert resp.status_code == 201
    STATE["grand_rest_dept"] = resp.json()["id"]

    resp = await e2e_client.post(
        f"/api/v1/setup/hotels/{STATE['grand_id']}/departments",
        json={
            "name": "Spa",
            "billing_type": "WEIGHT",
            "price_per_kg": 4.00,
            "weight_source": "SOILED",
        },
        headers=grand_admin,
    )
    assert resp.status_code == 201
    STATE["grand_spa_dept"] = resp.json()["id"]

    await print_tables(e2e_engine, ["departments"])


async def test_phase_03b_items_and_links(e2e_engine, e2e_client):
    sunrise_admin = _auth(STATE["sunrise_admin_token"])
    grand_admin = _auth(STATE["grand_admin_token"])

    for name, key in [
        ("Bedsheet", "bedsheet_id"),
        ("Towel", "towel_id"),
        ("Napkin", "napkin_id"),
        ("Bathrobe", "bathrobe_id"),
    ]:
        header = sunrise_admin if name in ("Bedsheet", "Towel") else grand_admin
        resp = await e2e_client.post(
            "/api/v1/setup/items", json={"name": name}, headers=header
        )
        assert resp.status_code == 201, f"Failed creating {name}: {resp.text}"
        STATE[key] = resp.json()["id"]

    links = [
        (STATE["sunrise_hk_dept"], STATE["bedsheet_id"], {"calculated_weight": 0.5}, sunrise_admin),
        (STATE["sunrise_hk_dept"], STATE["towel_id"], {"calculated_weight": 0.3}, sunrise_admin),
        (STATE["grand_hk_dept"], STATE["bedsheet_id"], {"calculated_weight": 0.5}, grand_admin),
        (STATE["grand_hk_dept"], STATE["towel_id"], {"calculated_weight": 0.3}, grand_admin),
        (STATE["grand_rest_dept"], STATE["napkin_id"], {"price_per_piece": 0.75}, grand_admin),
        (STATE["grand_spa_dept"], STATE["bathrobe_id"], {"calculated_weight": 1.2}, grand_admin),
        (STATE["grand_spa_dept"], STATE["towel_id"], {"calculated_weight": 0.3}, grand_admin),
    ]
    for dept_id, item_id, extra, header in links:
        resp = await e2e_client.post(
            f"/api/v1/setup/departments/{dept_id}/items",
            json={"item_id": item_id, **extra},
            headers=header,
        )
        assert resp.status_code == 201, f"Link failed {item_id} → {dept_id}: {resp.text}"

    resp = await e2e_client.get(
        f"/api/v1/setup/hotels/{STATE['sunrise_id']}/form-schema",
        headers=sunrise_admin,
    )
    assert resp.status_code == 200
    assert len(resp.json()["departments"]) == 1
    assert len(resp.json()["departments"][0]["items"]) == 2

    resp = await e2e_client.get(
        f"/api/v1/setup/hotels/{STATE['grand_id']}/form-schema",
        headers=grand_admin,
    )
    assert resp.status_code == 200
    assert len(resp.json()["departments"]) == 3

    await print_tables(e2e_engine, ["items_master", "dept_item_config"])


# ═══════════════════════════════════════════════════════════════════════════
# PHASE 4: Day 1 — Pickups (Grand CN-001 is multi-dept: HK + Restaurant)
# ═══════════════════════════════════════════════════════════════════════════


async def test_phase_04_day1_pickups(e2e_engine, e2e_client):
    sunrise_agent = _auth(STATE["sunrise_agent_token"])
    grand_agent = _auth(STATE["grand_agent_token"])

    # CN-001 Sunrise HK: 50 Bedsheet (2 damaged), 30 Towel, soiled=25
    resp = await e2e_client.post(
        "/api/v1/challans/pickup",
        json={
            "challan_number": "CN-001",
            "hotel_id": STATE["sunrise_id"],
            "departments": [{
                "dept_id": STATE["sunrise_hk_dept"],
                "soiled_weight": 25.00,
                "items": [
                    {"item_id": STATE["bedsheet_id"], "qty": 50, "damaged_qty": 2},
                    {"item_id": STATE["towel_id"], "qty": 30, "damaged_qty": 0},
                ],
            }],
        },
        headers=sunrise_agent,
    )
    assert resp.status_code == 201
    STATE["sunrise_pickup_cn001"] = resp.json()["id"]
    data = resp.json()
    assert data["challan_type"] == "PICKUP"
    assert data["challan_number"] == "CN-001"
    assert len(data["departments"]) == 1

    # CN-001 Grand: MULTI-DEPT — HK + Restaurant in one challan
    resp = await e2e_client.post(
        "/api/v1/challans/pickup",
        json={
            "challan_number": "CN-001",
            "hotel_id": STATE["grand_id"],
            "departments": [
                {
                    "dept_id": STATE["grand_hk_dept"],
                    "soiled_weight": 35.00,
                    "items": [
                        {"item_id": STATE["bedsheet_id"], "qty": 80, "damaged_qty": 0},
                        {"item_id": STATE["towel_id"], "qty": 40, "damaged_qty": 3},
                    ],
                },
                {
                    "dept_id": STATE["grand_rest_dept"],
                    "items": [
                        {"item_id": STATE["napkin_id"], "qty": 500, "damaged_qty": 0},
                    ],
                },
            ],
        },
        headers=grand_agent,
    )
    assert resp.status_code == 201
    data = resp.json()
    assert len(data["departments"]) == 2  # multi-dept!

    # CN-003 Grand Spa: 20 Bathrobe (1 damaged), 15 Towel, soiled=30
    resp = await e2e_client.post(
        "/api/v1/challans/pickup",
        json={
            "challan_number": "CN-003",
            "hotel_id": STATE["grand_id"],
            "departments": [{
                "dept_id": STATE["grand_spa_dept"],
                "soiled_weight": 30.00,
                "items": [
                    {"item_id": STATE["bathrobe_id"], "qty": 20, "damaged_qty": 1},
                    {"item_id": STATE["towel_id"], "qty": 15, "damaged_qty": 0},
                ],
            }],
        },
        headers=grand_agent,
    )
    assert resp.status_code == 201

    # Dashboard total: 50+30+80+40+500+20+15 = 735
    sa = _auth(STATE["sa_token"])
    resp = await e2e_client.get("/api/v1/dashboards/super-admin", headers=sa)
    assert resp.status_code == 200
    assert resp.json()["total_items_in_laundry"] == 735
    assert "total_weight_in_laundry_kg" in resp.json()

    # Pending deliveries
    resp = await e2e_client.get(
        f"/api/v1/challans/hotel/{STATE['sunrise_id']}/pending-deliveries",
        headers=sunrise_agent,
    )
    assert len(resp.json()) == 1

    resp = await e2e_client.get(
        f"/api/v1/challans/hotel/{STATE['grand_id']}/pending-deliveries",
        headers=grand_agent,
    )
    pending = resp.json()
    assert len(pending) == 2  # CN-001 (HK+Rest) and CN-003 (Spa)
    # Verify departments and items are included in pending response
    cn001_pending = next(p for p in pending if p["challan_number"] == "CN-001")
    assert len(cn001_pending["departments"]) == 2

    await print_tables(e2e_engine, ["challans", "challan_departments", "challan_items", "live_inventory_balance"])


# ═══════════════════════════════════════════════════════════════════════════
# PHASE 5: Day 1 — Deliveries (CN-003 Spa left pending)
# ═══════════════════════════════════════════════════════════════════════════


async def test_phase_05_day1_deliveries(e2e_engine, e2e_client):
    sunrise_agent = _auth(STATE["sunrise_agent_token"])
    grand_agent = _auth(STATE["grand_agent_token"])

    # CN-001 Sunrise delivery: HK [45 Bedsheet (5 dmg), 25 Towel], fresh=23
    resp = await e2e_client.post(
        "/api/v1/challans/delivery",
        json={
            "challan_number": "CN-001",
            "hotel_id": STATE["sunrise_id"],
            "departments": [{
                "dept_id": STATE["sunrise_hk_dept"],
                "fresh_weight": 23.00,
                "items": [
                    {"item_id": STATE["bedsheet_id"], "qty": 45, "damaged_qty": 5},
                    {"item_id": STATE["towel_id"], "qty": 25, "damaged_qty": 0},
                ],
            }],
        },
        headers=sunrise_agent,
    )
    assert resp.status_code == 201
    STATE["sunrise_delivery_cn001"] = resp.json()["id"]
    assert float(resp.json()["departments"][0]["fresh_weight"]) == 23.0

    # CN-001 Grand MULTI-DEPT delivery: HK + Restaurant
    resp = await e2e_client.post(
        "/api/v1/challans/delivery",
        json={
            "challan_number": "CN-001",
            "hotel_id": STATE["grand_id"],
            "departments": [
                {
                    "dept_id": STATE["grand_hk_dept"],
                    "fresh_weight": 33.00,
                    "items": [
                        {"item_id": STATE["bedsheet_id"], "qty": 70, "damaged_qty": 0},
                        {"item_id": STATE["towel_id"], "qty": 35, "damaged_qty": 5},
                    ],
                },
                {
                    "dept_id": STATE["grand_rest_dept"],
                    "items": [
                        {"item_id": STATE["napkin_id"], "qty": 480, "damaged_qty": 20},
                    ],
                },
            ],
        },
        headers=grand_agent,
    )
    assert resp.status_code == 201
    data = resp.json()
    assert len(data["departments"]) == 2

    # ── Verify Sunrise live tracking ──
    resp = await e2e_client.get(
        f"/api/v1/live-tracking/hotel/{STATE['sunrise_id']}",
        headers=sunrise_agent,
    )
    assert resp.status_code == 200
    s_items = {
        item["item_name"]: item
        for dept in resp.json()["departments"]
        for item in dept["items"]
    }
    assert s_items["Bedsheet"]["qty_in_laundry"] == 5
    assert s_items["Bedsheet"]["total_damaged_by_laundry"] == 3  # max(0, 5-2)
    assert s_items["Towel"]["qty_in_laundry"] == 5
    assert s_items["Towel"]["total_damaged_by_laundry"] == 0

    # ── Verify Grand live tracking ──
    resp = await e2e_client.get(
        f"/api/v1/live-tracking/hotel/{STATE['grand_id']}",
        headers=grand_agent,
    )
    assert resp.status_code == 200
    g_by_dept = {}
    for dept in resp.json()["departments"]:
        g_by_dept[dept["dept_name"]] = {
            item["item_name"]: item for item in dept["items"]
        }
    assert g_by_dept["Housekeeping"]["Bedsheet"]["qty_in_laundry"] == 10
    assert g_by_dept["Housekeeping"]["Towel"]["qty_in_laundry"] == 5
    assert g_by_dept["Housekeeping"]["Towel"]["total_damaged_by_laundry"] == 2
    assert g_by_dept["Restaurant"]["Napkin"]["qty_in_laundry"] == 20
    assert g_by_dept["Restaurant"]["Napkin"]["total_damaged_by_laundry"] == 20
    assert g_by_dept["Spa"]["Bathrobe"]["qty_in_laundry"] == 20
    assert g_by_dept["Spa"]["Towel"]["qty_in_laundry"] == 15

    # ── Pending deliveries ──
    resp = await e2e_client.get(
        f"/api/v1/challans/hotel/{STATE['sunrise_id']}/pending-deliveries",
        headers=sunrise_agent,
    )
    assert len(resp.json()) == 0

    resp = await e2e_client.get(
        f"/api/v1/challans/hotel/{STATE['grand_id']}/pending-deliveries",
        headers=grand_agent,
    )
    pending = resp.json()
    assert len(pending) == 1
    assert pending[0]["challan_number"] == "CN-003"

    # ── Damage report ──
    sa = _auth(STATE["sa_token"])
    resp = await e2e_client.get("/api/v1/quality-control/damages", headers=sa)
    assert resp.status_code == 200
    damage_by = {
        (d["hotel_name"], d["item_name"]): d["net_damage"]
        for d in resp.json()["challan_damage_summary"]
    }
    assert damage_by[("Hotel Sunrise", "Bedsheet")] == 3
    assert damage_by[("Hotel Grand", "Towel")] == 2
    assert damage_by[("Hotel Grand", "Napkin")] == 20

    await print_tables(e2e_engine, ["challans", "challan_departments", "live_inventory_balance"])


# ═══════════════════════════════════════════════════════════════════════════
# PHASE 6: Edit Delivery Challan
# ═══════════════════════════════════════════════════════════════════════════


async def test_phase_06_edit_delivery(e2e_engine, e2e_client):
    """Edit Sunrise CN-001 delivery: Bedsheet 45→48 (dmg 5→4).

    Old ledger reversal:  +45 bedsheet, -3 damage
    New ledger apply:     -48 bedsheet, +max(0, 4-2)=2 damage
    Net: bedsheet qty=50-48=2, damage=2
    """
    sunrise_agent = _auth(STATE["sunrise_agent_token"])

    resp = await e2e_client.patch(
        f"/api/v1/challans/{STATE['sunrise_delivery_cn001']}",
        json={
            "departments": [{
                "dept_id": STATE["sunrise_hk_dept"],
                "fresh_weight": 22.50,
                "items": [
                    {"item_id": STATE["bedsheet_id"], "qty": 48, "damaged_qty": 4},
                    {"item_id": STATE["towel_id"], "qty": 25, "damaged_qty": 0},
                ],
            }],
        },
        headers=sunrise_agent,
    )
    assert resp.status_code == 200
    edited = resp.json()
    assert edited["last_edited_at"] is not None
    assert edited["edited_by"] is not None

    resp = await e2e_client.get(
        f"/api/v1/live-tracking/hotel/{STATE['sunrise_id']}",
        headers=sunrise_agent,
    )
    assert resp.status_code == 200
    items = {
        item["item_name"]: item
        for dept in resp.json()["departments"]
        for item in dept["items"]
    }
    assert items["Bedsheet"]["qty_in_laundry"] == 2
    assert items["Bedsheet"]["total_damaged_by_laundry"] == 2
    assert items["Towel"]["qty_in_laundry"] == 5
    assert items["Towel"]["total_damaged_by_laundry"] == 0

    await print_tables(e2e_engine, ["challan_departments", "challan_items", "live_inventory_balance"])


# ═══════════════════════════════════════════════════════════════════════════
# PHASE 7: Day 2 — Another Pickup/Delivery Cycle
# ═══════════════════════════════════════════════════════════════════════════


async def test_phase_07_day2_cycle(e2e_engine, e2e_client):
    sunrise_agent = _auth(STATE["sunrise_agent_token"])
    grand_agent = _auth(STATE["grand_agent_token"])

    # CN-004 Sunrise HK pickup: 40 Bedsheet (1 dmg), 25 Towel, soiled=20
    resp = await e2e_client.post(
        "/api/v1/challans/pickup",
        json={
            "challan_number": "CN-004",
            "hotel_id": STATE["sunrise_id"],
            "departments": [{
                "dept_id": STATE["sunrise_hk_dept"],
                "soiled_weight": 20.00,
                "items": [
                    {"item_id": STATE["bedsheet_id"], "qty": 40, "damaged_qty": 1},
                    {"item_id": STATE["towel_id"], "qty": 25, "damaged_qty": 0},
                ],
            }],
        },
        headers=sunrise_agent,
    )
    assert resp.status_code == 201

    # Deliver yesterday's pending CN-003 Grand Spa
    resp = await e2e_client.post(
        "/api/v1/challans/delivery",
        json={
            "challan_number": "CN-003",
            "hotel_id": STATE["grand_id"],
            "departments": [{
                "dept_id": STATE["grand_spa_dept"],
                "fresh_weight": 28.00,
                "items": [
                    {"item_id": STATE["bathrobe_id"], "qty": 18, "damaged_qty": 2},
                    {"item_id": STATE["towel_id"], "qty": 15, "damaged_qty": 0},
                ],
            }],
        },
        headers=grand_agent,
    )
    assert resp.status_code == 201

    # CN-005 Grand Spa pickup: 15 Bathrobe, 10 Towel, soiled=28
    resp = await e2e_client.post(
        "/api/v1/challans/pickup",
        json={
            "challan_number": "CN-005",
            "hotel_id": STATE["grand_id"],
            "departments": [{
                "dept_id": STATE["grand_spa_dept"],
                "soiled_weight": 28.00,
                "items": [
                    {"item_id": STATE["bathrobe_id"], "qty": 15, "damaged_qty": 0},
                    {"item_id": STATE["towel_id"], "qty": 10, "damaged_qty": 0},
                ],
            }],
        },
        headers=grand_agent,
    )
    assert resp.status_code == 201

    # CN-004 Sunrise HK delivery: 38 Bedsheet (4 dmg), 22 Towel, fresh=18
    resp = await e2e_client.post(
        "/api/v1/challans/delivery",
        json={
            "challan_number": "CN-004",
            "hotel_id": STATE["sunrise_id"],
            "departments": [{
                "dept_id": STATE["sunrise_hk_dept"],
                "fresh_weight": 18.00,
                "items": [
                    {"item_id": STATE["bedsheet_id"], "qty": 38, "damaged_qty": 4},
                    {"item_id": STATE["towel_id"], "qty": 22, "damaged_qty": 0},
                ],
            }],
        },
        headers=sunrise_agent,
    )
    assert resp.status_code == 201

    # ── Verify final Sunrise ledger ──
    resp = await e2e_client.get(
        f"/api/v1/live-tracking/hotel/{STATE['sunrise_id']}",
        headers=sunrise_agent,
    )
    assert resp.status_code == 200
    s_items = {
        item["item_name"]: item
        for dept in resp.json()["departments"]
        for item in dept["items"]
    }
    assert s_items["Bedsheet"]["qty_in_laundry"] == 4       # 2+40-38
    assert s_items["Bedsheet"]["total_damaged_by_laundry"] == 3  # 2+1
    assert s_items["Towel"]["qty_in_laundry"] == 8          # 5+25-22
    assert s_items["Towel"]["total_damaged_by_laundry"] == 0

    # ── Verify final Grand ledger ──
    resp = await e2e_client.get(
        f"/api/v1/live-tracking/hotel/{STATE['grand_id']}",
        headers=grand_agent,
    )
    assert resp.status_code == 200
    g_by_dept = {}
    for dept in resp.json()["departments"]:
        g_by_dept[dept["dept_name"]] = {
            item["item_name"]: item for item in dept["items"]
        }
    assert g_by_dept["Housekeeping"]["Bedsheet"]["qty_in_laundry"] == 10
    assert g_by_dept["Housekeeping"]["Towel"]["qty_in_laundry"] == 5
    assert g_by_dept["Restaurant"]["Napkin"]["qty_in_laundry"] == 20
    assert g_by_dept["Spa"]["Bathrobe"]["qty_in_laundry"] == 17  # 20-18+15
    assert g_by_dept["Spa"]["Bathrobe"]["total_damaged_by_laundry"] == 1
    assert g_by_dept["Spa"]["Towel"]["qty_in_laundry"] == 10     # 15-15+10

    # ── Challan history counts ──
    resp = await e2e_client.get(
        f"/api/v1/challans/hotel/{STATE['sunrise_id']}",
        headers=sunrise_agent,
    )
    assert resp.json()["total"] == 4  # 2 pickups + 2 deliveries

    resp = await e2e_client.get(
        f"/api/v1/challans/hotel/{STATE['grand_id']}?challan_type=PICKUP",
        headers=grand_agent,
    )
    assert resp.json()["total"] == 3  # CN-001 (multi-dept), CN-003, CN-005

    # ── Pending deliveries ──
    resp = await e2e_client.get(
        f"/api/v1/challans/hotel/{STATE['grand_id']}/pending-deliveries",
        headers=grand_agent,
    )
    pending = resp.json()
    assert len(pending) == 1
    assert pending[0]["challan_number"] == "CN-005"

    resp = await e2e_client.get(
        f"/api/v1/challans/hotel/{STATE['sunrise_id']}/pending-deliveries",
        headers=sunrise_agent,
    )
    assert len(resp.json()) == 0

    await print_tables(e2e_engine, ["challans", "challan_departments", "live_inventory_balance"])


# ═══════════════════════════════════════════════════════════════════════════
# PHASE 8: Billing Reports (Summary + Detailed)
# ═══════════════════════════════════════════════════════════════════════════


async def test_phase_08a_billing_default(e2e_client):
    sa = _auth(STATE["sa_token"])
    today = date.today().isoformat()

    resp = await e2e_client.get(
        f"/api/v1/reports/billing?start_date={today}&end_date={today}",
        headers=sa,
    )
    assert resp.status_code == 200
    billing = resp.json()
    assert len(billing["hotels"]) == 2

    hotels = {h["hotel_name"]: h for h in billing["hotels"]}

    # ── Hotel Sunrise: HK, WEIGHT, default=SOILED ──
    sunrise = hotels["Hotel Sunrise"]
    assert len(sunrise["departments"]) == 1
    hk = sunrise["departments"][0]
    assert hk["billing_type"] == "WEIGHT"
    assert hk["soiled_weight_kg"] == pytest.approx(45.0)       # 25+20
    assert hk["soiled_subtotal"] == pytest.approx(135.0)
    s_calc_wt = (50 + 40) * 0.5 + (30 + 25) * 0.3              # 61.5
    assert hk["calculated_weight_kg"] == pytest.approx(s_calc_wt)
    # Verify fresh weight is present (from deliveries)
    assert "fresh_weight_kg" in hk
    assert hk["subtotal"] == pytest.approx(135.0)               # SOILED default
    assert sunrise["damage_liability"] == 3.0

    # ── Hotel Grand ──
    grand = hotels["Hotel Grand"]
    dept_map = {d["dept_name"]: d for d in grand["departments"]}

    ghk = dept_map["Housekeeping"]
    g_hk_calc = 80 * 0.5 + 40 * 0.3  # 52
    assert ghk["calculated_weight_kg"] == pytest.approx(g_hk_calc)
    assert ghk["subtotal"] == pytest.approx(g_hk_calc * 2.50)   # 130

    rest = dept_map["Restaurant"]
    assert rest["billing_type"] == "PIECE"
    assert rest["items"][0]["quantity"] == 500
    assert rest["subtotal"] == pytest.approx(375.0)

    spa = dept_map["Spa"]
    assert spa["soiled_weight_kg"] == pytest.approx(58.0)       # 30+28
    assert spa["subtotal"] == pytest.approx(58.0 * 4.0)         # 232


async def test_phase_08b_billing_fresh_override(e2e_client):
    """FRESH weight mode uses delivery fresh_weight values."""
    sa = _auth(STATE["sa_token"])
    today = date.today().isoformat()

    resp = await e2e_client.get(
        f"/api/v1/reports/billing?start_date={today}&end_date={today}"
        f"&hotel_id={STATE['sunrise_id']}&weight_mode=FRESH",
        headers=sa,
    )
    assert resp.status_code == 200
    hk = resp.json()["hotels"][0]["departments"][0]
    # fresh_weight = 22.50 (edited CN-001 delivery) + 18.00 (CN-004 delivery) = 40.50
    assert hk["fresh_weight_kg"] == pytest.approx(40.5)
    assert hk["fresh_subtotal"] == pytest.approx(40.5 * 3.0)  # 121.5
    assert hk["subtotal"] == pytest.approx(121.5)


async def test_phase_08c_billing_calculated_override(e2e_client):
    sa = _auth(STATE["sa_token"])
    today = date.today().isoformat()

    resp = await e2e_client.get(
        f"/api/v1/reports/billing?start_date={today}&end_date={today}"
        f"&hotel_id={STATE['sunrise_id']}&weight_mode=CALCULATED",
        headers=sa,
    )
    assert resp.status_code == 200
    hk = resp.json()["hotels"][0]["departments"][0]
    calc_wt = (50 + 40) * 0.5 + (30 + 25) * 0.3  # 61.5
    assert hk["subtotal"] == pytest.approx(calc_wt * 3.0)       # 184.5


async def test_phase_08d_detailed_billing(e2e_client):
    """Detailed billing view returns challan-wise breakdown."""
    sa = _auth(STATE["sa_token"])
    today = date.today().isoformat()

    resp = await e2e_client.get(
        f"/api/v1/reports/billing?start_date={today}&end_date={today}"
        f"&hotel_id={STATE['grand_id']}&view=detailed",
        headers=sa,
    )
    assert resp.status_code == 200
    data = resp.json()
    h = data["hotels"][0]
    assert "challans" in h
    # Grand has 3 pickup challans: CN-001 (multi-dept), CN-003, CN-005
    assert len(h["challans"]) == 3
    cn001 = next(c for c in h["challans"] if c["challan_number"] == "CN-001")
    assert len(cn001["departments"]) == 2  # HK + Restaurant
    assert cn001["challan_total"] > 0
    assert h["grand_total"] > 0


# ═══════════════════════════════════════════════════════════════════════════
# PHASE 9: Access Control Checks
# ═══════════════════════════════════════════════════════════════════════════


async def test_phase_09a_cross_tenant_403(e2e_client):
    sunrise_admin = _auth(STATE["sunrise_admin_token"])

    resp = await e2e_client.get(
        f"/api/v1/challans/hotel/{STATE['grand_id']}",
        headers=sunrise_admin,
    )
    assert resp.status_code == 403

    resp = await e2e_client.get(
        f"/api/v1/live-tracking/hotel/{STATE['grand_id']}",
        headers=sunrise_admin,
    )
    assert resp.status_code == 403


async def test_phase_09b_role_based_403(e2e_client):
    sunrise_agent = _auth(STATE["sunrise_agent_token"])

    resp = await e2e_client.get(
        "/api/v1/dashboards/super-admin",
        headers=sunrise_agent,
    )
    assert resp.status_code == 403


async def test_phase_09c_agent_cross_hotel_403(e2e_client):
    sunrise_agent = _auth(STATE["sunrise_agent_token"])

    resp = await e2e_client.get(
        f"/api/v1/live-tracking/hotel/{STATE['grand_id']}",
        headers=sunrise_agent,
    )
    assert resp.status_code == 403


async def test_phase_09d_over_delivery_rejected(e2e_client):
    sunrise_agent = _auth(STATE["sunrise_agent_token"])

    resp = await e2e_client.post(
        "/api/v1/challans/delivery",
        json={
            "challan_number": "CN-004",
            "hotel_id": STATE["sunrise_id"],
            "departments": [{
                "dept_id": STATE["sunrise_hk_dept"],
                "items": [
                    {"item_id": STATE["bedsheet_id"], "qty": 99999},
                ],
            }],
        },
        headers=sunrise_agent,
    )
    assert resp.status_code in (400, 409, 500)
