from unittest.mock import patch

import pytest
from jose import jwt

from app.core.config import settings
from app.core.security import ALGORITHM
from app.models.user import UserRole
from tests.conftest import seed_hotel, seed_user

pytestmark = pytest.mark.asyncio(loop_scope="session")


MOCK_GOOGLE_VERIFY = "app.api.v1.auth.google_id_token.verify_oauth2_token"


# ── Integration: POST /api/v1/auth/google ──


async def test_google_login_success(client, db):
    await seed_user(db, google_email="admin@gmail.com")

    with patch(MOCK_GOOGLE_VERIFY) as mock_verify:
        mock_verify.return_value = {
            "email": "admin@gmail.com",
            "email_verified": True,
            "aud": settings.GOOGLE_CLIENT_ID,
        }
        r = await client.post("/api/v1/auth/google", json={"id_token": "fake-google-token"})

    assert r.status_code == 200
    data = r.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"


async def test_google_login_returns_valid_jwt(client, db):
    user = await seed_user(db, google_email="admin2@gmail.com")

    with patch(MOCK_GOOGLE_VERIFY) as mock_verify:
        mock_verify.return_value = {
            "email": "admin2@gmail.com",
            "email_verified": True,
            "aud": settings.GOOGLE_CLIENT_ID,
        }
        r = await client.post("/api/v1/auth/google", json={"id_token": "fake-token"})

    token = r.json()["access_token"]
    payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[ALGORITHM])
    assert payload["sub"] == str(user.id)
    assert payload["role"] == "SUPER_ADMIN"
    assert "exp" in payload


async def test_google_login_user_not_found(client, db):
    with patch(MOCK_GOOGLE_VERIFY) as mock_verify:
        mock_verify.return_value = {
            "email": "unknown@gmail.com",
            "email_verified": True,
            "aud": settings.GOOGLE_CLIENT_ID,
        }
        r = await client.post("/api/v1/auth/google", json={"id_token": "fake-token"})

    assert r.status_code == 404
    assert r.json()["detail"] == "User not found"


async def test_google_login_invalid_token(client, db):
    with patch(MOCK_GOOGLE_VERIFY) as mock_verify:
        mock_verify.side_effect = ValueError("Invalid token")
        r = await client.post("/api/v1/auth/google", json={"id_token": "bad-token"})

    assert r.status_code == 401
    assert r.json()["detail"] == "Invalid Google token"


async def test_google_login_inactive_user(client, db):
    await seed_user(db, google_email="inactive@gmail.com", is_active=False)

    with patch(MOCK_GOOGLE_VERIFY) as mock_verify:
        mock_verify.return_value = {
            "email": "inactive@gmail.com",
            "email_verified": True,
            "aud": settings.GOOGLE_CLIENT_ID,
        }
        r = await client.post("/api/v1/auth/google", json={"id_token": "fake-token"})

    assert r.status_code == 401
    assert r.json()["detail"] == "Account is inactive"


async def test_google_login_email_not_verified(client, db):
    await seed_user(db, google_email="unverified@gmail.com")

    with patch(MOCK_GOOGLE_VERIFY) as mock_verify:
        mock_verify.return_value = {
            "email": "unverified@gmail.com",
            "email_verified": False,
            "aud": settings.GOOGLE_CLIENT_ID,
        }
        r = await client.post("/api/v1/auth/google", json={"id_token": "fake-token"})

    assert r.status_code == 401
    assert r.json()["detail"] == "Email not verified by Google"


async def test_google_login_hotel_admin_token_contains_hotel_id(client, db):
    hotel = await seed_hotel(db, name="JWT Hotel")
    await seed_user(
        db, google_email="hadmin@gmail.com",
        role=UserRole.HOTEL_ADMIN, hotel_id=hotel.id,
    )

    with patch(MOCK_GOOGLE_VERIFY) as mock_verify:
        mock_verify.return_value = {
            "email": "hadmin@gmail.com",
            "email_verified": True,
            "aud": settings.GOOGLE_CLIENT_ID,
        }
        r = await client.post("/api/v1/auth/google", json={"id_token": "fake-token"})

    token = r.json()["access_token"]
    payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[ALGORITHM])
    assert payload["hotel_id"] == str(hotel.id)
    assert payload["role"] == "HOTEL_ADMIN"


async def test_google_login_case_insensitive_email(client, db):
    await seed_user(db, google_email="mixedcase@gmail.com")

    with patch(MOCK_GOOGLE_VERIFY) as mock_verify:
        mock_verify.return_value = {
            "email": "MixedCase@Gmail.COM",
            "email_verified": True,
            "aud": settings.GOOGLE_CLIENT_ID,
        }
        r = await client.post("/api/v1/auth/google", json={"id_token": "fake-token"})

    assert r.status_code == 200
    assert "access_token" in r.json()
