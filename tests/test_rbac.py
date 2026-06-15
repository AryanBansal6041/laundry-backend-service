import uuid

import pytest

from app.models.user import UserRole
from tests.conftest import auth_header, seed_hotel, seed_mapping, seed_user

pytestmark = pytest.mark.asyncio(loop_scope="session")


# ── Unauthenticated access ──


async def test_no_token_returns_403(client):
    r = await client.get("/api/v1/admin/hotels")
    assert r.status_code == 403


async def test_invalid_token_returns_401(client):
    r = await client.get(
        "/api/v1/admin/hotels",
        headers={"Authorization": "Bearer totally-invalid-token"},
    )
    assert r.status_code == 401


# ── Super Admin access ──


async def test_super_admin_can_create_hotel(client, db):
    admin = await seed_user(db, google_email="sa1@test.com")
    headers = auth_header(admin)

    r = await client.post("/api/v1/admin/hotels", json={"name": "Hotel A"}, headers=headers)
    assert r.status_code == 201
    assert r.json()["name"] == "Hotel A"


async def test_super_admin_can_list_hotels(client, db):
    admin = await seed_user(db, google_email="sa2@test.com")
    await seed_hotel(db, name="H1")
    await seed_hotel(db, name="H2")
    headers = auth_header(admin)

    r = await client.get("/api/v1/admin/hotels", headers=headers)
    assert r.status_code == 200
    assert len(r.json()) >= 2


async def test_super_admin_can_create_user(client, db):
    admin = await seed_user(db, google_email="sa3@test.com")
    headers = auth_header(admin)

    r = await client.post("/api/v1/admin/users", json={
        "google_email": "newagent@gmail.com", "role": "SERVICE_AGENT",
    }, headers=headers)
    assert r.status_code == 201
    assert r.json()["role"] == "SERVICE_AGENT"
    assert r.json()["google_email"] == "newagent@gmail.com"


async def test_super_admin_can_create_mapping(client, db):
    admin = await seed_user(db, google_email="sa4@test.com")
    agent = await seed_user(db, google_email="agt1@test.com", role=UserRole.SERVICE_AGENT)
    hotel = await seed_hotel(db, name="Mapped Hotel")
    headers = auth_header(admin)

    r = await client.post("/api/v1/admin/mappings", json={
        "agent_id": str(agent.id), "hotel_id": str(hotel.id),
    }, headers=headers)
    assert r.status_code == 201


# ── Hotel Admin restrictions ──


async def test_hotel_admin_cannot_create_hotel(client, db):
    hotel = await seed_hotel(db, name="HA Hotel")
    ha = await seed_user(
        db, google_email="ha1@test.com",
        role=UserRole.HOTEL_ADMIN, hotel_id=hotel.id,
    )
    headers = auth_header(ha)

    r = await client.post("/api/v1/admin/hotels", json={"name": "Nope"}, headers=headers)
    assert r.status_code == 403


async def test_hotel_admin_cannot_create_user(client, db):
    hotel = await seed_hotel(db, name="HA Hotel2")
    ha = await seed_user(
        db, google_email="ha2@test.com",
        role=UserRole.HOTEL_ADMIN, hotel_id=hotel.id,
    )
    headers = auth_header(ha)

    r = await client.post("/api/v1/admin/users", json={
        "google_email": "hacked@gmail.com", "role": "SERVICE_AGENT",
    }, headers=headers)
    assert r.status_code == 403


async def test_hotel_admin_cannot_list_hotels(client, db):
    hotel = await seed_hotel(db, name="HA Hotel3")
    ha = await seed_user(
        db, google_email="ha3@test.com",
        role=UserRole.HOTEL_ADMIN, hotel_id=hotel.id,
    )
    headers = auth_header(ha)

    r = await client.get("/api/v1/admin/hotels", headers=headers)
    assert r.status_code == 403


# ── Service Agent restrictions ──


async def test_agent_cannot_access_admin_endpoints(client, db):
    agent = await seed_user(
        db, google_email="ag1@test.com",
        role=UserRole.SERVICE_AGENT,
    )
    headers = auth_header(agent)

    r = await client.get("/api/v1/admin/hotels", headers=headers)
    assert r.status_code == 403

    r = await client.post("/api/v1/admin/hotels", json={"name": "X"}, headers=headers)
    assert r.status_code == 403

    r = await client.post("/api/v1/admin/users", json={
        "google_email": "x@test.com", "role": "SERVICE_AGENT",
    }, headers=headers)
    assert r.status_code == 403


# ── Conflict handling ──


async def test_duplicate_email_returns_409(client, db):
    admin = await seed_user(db, google_email="sa_dup@test.com")
    headers = auth_header(admin)

    await client.post("/api/v1/admin/users", json={
        "google_email": "duper@gmail.com", "role": "SERVICE_AGENT",
    }, headers=headers)

    r = await client.post("/api/v1/admin/users", json={
        "google_email": "duper@gmail.com", "role": "SERVICE_AGENT",
    }, headers=headers)
    assert r.status_code == 409


async def test_duplicate_mapping_returns_409(client, db):
    admin = await seed_user(db, google_email="sa_map@test.com")
    agent = await seed_user(db, google_email="agt_map@test.com", role=UserRole.SERVICE_AGENT)
    hotel = await seed_hotel(db, name="Dup Map Hotel")
    headers = auth_header(admin)

    await client.post("/api/v1/admin/mappings", json={
        "agent_id": str(agent.id), "hotel_id": str(hotel.id),
    }, headers=headers)

    r = await client.post("/api/v1/admin/mappings", json={
        "agent_id": str(agent.id), "hotel_id": str(hotel.id),
    }, headers=headers)
    assert r.status_code == 409


async def test_mapping_nonexistent_agent_returns_404(client, db):
    admin = await seed_user(db, google_email="sa_404a@test.com")
    hotel = await seed_hotel(db, name="404 Hotel")
    headers = auth_header(admin)

    r = await client.post("/api/v1/admin/mappings", json={
        "agent_id": str(uuid.uuid4()), "hotel_id": str(hotel.id),
    }, headers=headers)
    assert r.status_code == 404


async def test_mapping_nonexistent_hotel_returns_404(client, db):
    admin = await seed_user(db, google_email="sa_404h@test.com")
    agent = await seed_user(db, google_email="agt_404@test.com", role=UserRole.SERVICE_AGENT)
    headers = auth_header(admin)

    r = await client.post("/api/v1/admin/mappings", json={
        "agent_id": str(agent.id), "hotel_id": str(uuid.uuid4()),
    }, headers=headers)
    assert r.status_code == 404
