import pytest

from app.models.department import BillingType, WeightSource
from app.models.user import UserRole
from tests.conftest import (
    auth_header,
    seed_department,
    seed_dept_item_link,
    seed_hotel,
    seed_item,
    seed_user,
)

pytestmark = pytest.mark.asyncio(loop_scope="session")


async def test_create_department_weight_with_source(client, db):
    admin = await seed_user(db, google_email="setup_sa1@test.com")
    hotel = await seed_hotel(db, name="Dept Hotel 1")
    headers = auth_header(admin)

    r = await client.post(f"/api/v1/setup/hotels/{hotel.id}/departments", json={
        "name": "Housekeeping",
        "billing_type": "WEIGHT",
        "price_per_kg": 2.50,
        "weight_source": "SOILED",
    }, headers=headers)

    assert r.status_code == 201
    data = r.json()
    assert data["name"] == "Housekeeping"
    assert data["billing_type"] == "WEIGHT"
    assert float(data["price_per_kg"]) == 2.50
    assert data["weight_source"] == "SOILED"
    assert data["hotel_id"] == str(hotel.id)


async def test_create_department_calculated_source(client, db):
    admin = await seed_user(db, google_email="setup_sa1b@test.com")
    hotel = await seed_hotel(db, name="Dept Hotel 1b")
    headers = auth_header(admin)

    r = await client.post(f"/api/v1/setup/hotels/{hotel.id}/departments", json={
        "name": "Spa",
        "billing_type": "WEIGHT",
        "price_per_kg": 5.00,
        "weight_source": "CALCULATED",
    }, headers=headers)

    assert r.status_code == 201
    assert r.json()["weight_source"] == "CALCULATED"


async def test_create_department_fresh_source(client, db):
    admin = await seed_user(db, google_email="setup_sa1c@test.com")
    hotel = await seed_hotel(db, name="Dept Hotel 1c")
    headers = auth_header(admin)

    r = await client.post(f"/api/v1/setup/hotels/{hotel.id}/departments", json={
        "name": "Laundry Room",
        "billing_type": "WEIGHT",
        "price_per_kg": 4.00,
        "weight_source": "FRESH",
    }, headers=headers)

    assert r.status_code == 201
    assert r.json()["weight_source"] == "FRESH"


async def test_create_department_piece(client, db):
    admin = await seed_user(db, google_email="setup_sa2@test.com")
    hotel = await seed_hotel(db, name="Dept Hotel 2")
    headers = auth_header(admin)

    r = await client.post(f"/api/v1/setup/hotels/{hotel.id}/departments", json={
        "name": "Cafe",
        "billing_type": "PIECE",
    }, headers=headers)

    assert r.status_code == 201
    data = r.json()
    assert data["billing_type"] == "PIECE"
    assert data["price_per_kg"] is None
    assert data["weight_source"] is None


async def test_create_item(client, db):
    admin = await seed_user(db, google_email="setup_sa3@test.com")
    headers = auth_header(admin)

    r = await client.post("/api/v1/setup/items", json={"name": "Bedsheet King Size"}, headers=headers)

    assert r.status_code == 201
    assert r.json()["name"] == "Bedsheet King Size"


async def test_list_items(client, db):
    admin = await seed_user(db, google_email="setup_sa4@test.com")
    await seed_item(db, name="Napkin")
    await seed_item(db, name="Towel")
    headers = auth_header(admin)

    r = await client.get("/api/v1/setup/items", headers=headers)

    assert r.status_code == 200
    names = [i["name"] for i in r.json()]
    assert "Napkin" in names
    assert "Towel" in names


async def test_link_item_with_calculated_weight(client, db):
    admin = await seed_user(db, google_email="setup_sa5@test.com")
    hotel = await seed_hotel(db, name="Link Hotel")
    dept = await seed_department(db, hotel_id=hotel.id, name="Housekeeping",
                                 billing_type=BillingType.WEIGHT, price_per_kg=2.00)
    item = await seed_item(db, name="Towel Large")
    headers = auth_header(admin)

    r = await client.post(f"/api/v1/setup/departments/{dept.id}/items", json={
        "item_id": str(item.id),
        "calculated_weight": 0.75,
    }, headers=headers)

    assert r.status_code == 201
    data = r.json()
    assert data["dept_id"] == str(dept.id)
    assert data["item_id"] == str(item.id)
    assert float(data["calculated_weight"]) == 0.75


async def test_link_item_with_price_per_piece(client, db):
    admin = await seed_user(db, google_email="setup_sa5b@test.com")
    hotel = await seed_hotel(db, name="Link Hotel B")
    dept = await seed_department(db, hotel_id=hotel.id, name="Cafe",
                                 billing_type=BillingType.PIECE, price_per_kg=None)
    item = await seed_item(db, name="Cloth Napkin")
    headers = auth_header(admin)

    r = await client.post(f"/api/v1/setup/departments/{dept.id}/items", json={
        "item_id": str(item.id),
        "price_per_piece": 0.50,
    }, headers=headers)

    assert r.status_code == 201
    assert float(r.json()["price_per_piece"]) == 0.50


async def test_form_schema_includes_new_fields(client, db):
    admin = await seed_user(db, google_email="setup_sa6@test.com")
    hotel = await seed_hotel(db, name="Schema Hotel")
    headers = auth_header(admin)

    dept_w = await seed_department(
        db, hotel_id=hotel.id, name="Housekeeping",
        billing_type=BillingType.WEIGHT, price_per_kg=2.00,
        weight_source=WeightSource.CALCULATED,
    )
    dept_p = await seed_department(
        db, hotel_id=hotel.id, name="Restaurant",
        billing_type=BillingType.PIECE, price_per_kg=None,
        weight_source=None,
    )

    item_bed = await seed_item(db, name="Bedsheet Standard")
    item_nap = await seed_item(db, name="Table Napkin")

    await seed_dept_item_link(db, dept_id=dept_w.id, item_id=item_bed.id, calculated_weight=1.5)
    await seed_dept_item_link(db, dept_id=dept_p.id, item_id=item_nap.id, price_per_piece=0.75)

    r = await client.get(f"/api/v1/setup/hotels/{hotel.id}/form-schema", headers=headers)

    assert r.status_code == 200
    data = r.json()
    assert data["hotel_id"] == str(hotel.id)
    assert len(data["departments"]) == 2

    hk = next(d for d in data["departments"] if d["name"] == "Housekeeping")
    assert hk["billing_type"] == "WEIGHT"
    assert hk["weight_source"] == "CALCULATED"
    assert float(hk["price_per_kg"]) == 2.00
    assert len(hk["items"]) == 1
    assert hk["items"][0]["name"] == "Bedsheet Standard"
    assert float(hk["items"][0]["calculated_weight"]) == 1.5

    rest = next(d for d in data["departments"] if d["name"] == "Restaurant")
    assert rest["billing_type"] == "PIECE"
    assert rest["weight_source"] is None
    assert len(rest["items"]) == 1
    assert float(rest["items"][0]["price_per_piece"]) == 0.75


async def test_create_department_tenant_scoped(client, db):
    hotel_a = await seed_hotel(db, name="Hotel A Scoped")
    hotel_b = await seed_hotel(db, name="Hotel B Scoped")
    ha = await seed_user(
        db, google_email="setup_ha1@test.com",
        role=UserRole.HOTEL_ADMIN, hotel_id=hotel_a.id,
    )
    headers = auth_header(ha)

    r_own = await client.post(f"/api/v1/setup/hotels/{hotel_a.id}/departments", json={
        "name": "Spa", "billing_type": "WEIGHT", "price_per_kg": 3.00,
    }, headers=headers)
    assert r_own.status_code == 201

    r_other = await client.post(f"/api/v1/setup/hotels/{hotel_b.id}/departments", json={
        "name": "Spa", "billing_type": "WEIGHT", "price_per_kg": 3.00,
    }, headers=headers)
    assert r_other.status_code == 403
