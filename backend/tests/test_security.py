import httpx
from fastapi.testclient import TestClient

from app.main import create_app
from tests.asgi_helpers import asgi_request
from tests.conftest import TEST_KEY, make_client_factory


def app_for(settings, csv_text):
    return create_app(settings, make_client_factory(lambda r: httpx.Response(200, text=csv_text)))


def test_ingest_refuses_non_local_client(settings, csv_text):
    # Peer address chosen at the ASGI layer (works on every supported Starlette; TestClient(client=...) is not available in old ones).
    status, _, _ = asgi_request(app_for(settings, csv_text), "POST", "/api/ingest", client=("203.0.113.9", 5000))
    assert status == 403
    assert asgi_request(app_for(settings, csv_text), "POST", "/api/ingest", client=("127.0.0.1", 5000))[0] == 200   # same app, loopback peer: allowed


def test_ingest_refuses_proxied_requests(settings, csv_text):
    c = TestClient(app_for(settings, csv_text))
    for h in ("X-Forwarded-For", "Forwarded", "X-Real-IP"):
        assert c.post("/api/ingest", headers={h: "198.51.100.1"}).status_code == 403


def test_ingest_refuses_foreign_origin_and_host(settings, csv_text):
    c = TestClient(app_for(settings, csv_text))
    assert c.post("/api/ingest", headers={"Origin": "https://evil.example"}).status_code == 403
    assert c.post("/api/ingest", headers={"Host": "attacker.example"}).status_code == 403
    assert c.post("/api/ingest", headers={"Origin": "http://localhost:5173"}).status_code == 200


def test_cors_is_not_authentication(settings, csv_text):
    status, _, _ = asgi_request(app_for(settings, csv_text), "POST", "/api/ingest", headers={"Origin": "http://localhost:5173"},
                                client=("203.0.113.9", 5000))   # allowed CORS origin, wrong client
    assert status == 403


def test_key_never_in_any_response(settings, csv_text):
    c = TestClient(app_for(settings, csv_text))
    bodies = [c.post("/api/ingest").text, c.get("/api/health").text, c.get("/api/observations").text, c.get("/openapi.json").text]
    assert all(TEST_KEY not in b for b in bodies)
