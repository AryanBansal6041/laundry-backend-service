import pytest

pytestmark = pytest.mark.asyncio(loop_scope="session")


async def test_unhandled_exception_returns_json(client, db):
    resp = await client.get("/_test/error")
    assert resp.status_code == 500
    body = resp.json()
    assert body["detail"] == "Internal server error"
    assert body["status_code"] == 500


async def test_request_id_in_response_headers(client, db):
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert "x-request-id" in resp.headers
    rid = resp.headers["x-request-id"]
    assert len(rid) > 0


async def test_request_id_forwarded_from_client(client, db):
    custom_id = "my-custom-request-id-123"
    resp = await client.get("/health", headers={"X-Request-ID": custom_id})
    assert resp.status_code == 200
    assert resp.headers["x-request-id"] == custom_id
