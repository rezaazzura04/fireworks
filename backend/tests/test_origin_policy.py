"""Which browser Origins may call the API. Browsers treat http://localhost:5173 and http://127.0.0.1:5173 as DIFFERENT origins,
so the defaults list both loopback spellings of the dev server explicitly. Anything else is refused, CORS is never authentication,
and the Host / proxy-header / client-address / token rules are unchanged by the Origin choice."""
from dataclasses import replace

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings, load_settings
from app.main import create_app
from tests.asgi_helpers import asgi_request
from tests.conftest import make_client_factory, mk_settings

OK = ("http://localhost:5173", "http://127.0.0.1:5173")
FOREIGN = ["https://evil.example", "http://evil.example:5173", "http://localhost:5174", "http://127.0.0.1:5174", "https://localhost:5173",
           "https://127.0.0.1:5173", "http://localhost.evil.example:5173", "http://127.0.0.1.evil.example:5173", "http://0.0.0.0:5173",
           "http://[::1]:5173", "null", "*", "file://"]


def make(tmp_path, csv_text, **kw):
    s = replace(mk_settings(tmp_path), **kw)
    return create_app(s, make_client_factory(lambda r: httpx.Response(200, text=csv_text)))


def test_defaults_list_both_loopback_spellings_and_no_wildcard():
    d = Settings().cors_origins
    assert set(d) == set(OK) and "*" not in d


@pytest.mark.parametrize("origin", OK)
def test_allowed_origins_can_ingest_and_read(tmp_path, csv_text, origin):
    app = make(tmp_path, csv_text)
    assert asgi_request(app, "POST", "/api/ingest", headers={"Origin": origin})[0] == 200
    status, headers, _ = asgi_request(app, "GET", "/api/health", headers={"Origin": origin})
    assert status == 200 and headers.get("access-control-allow-origin") == origin


@pytest.mark.parametrize("origin", FOREIGN)
def test_every_other_origin_is_refused_for_ingest_and_gets_no_cors_grant(tmp_path, csv_text, origin):
    app = make(tmp_path, csv_text)
    assert asgi_request(app, "POST", "/api/ingest", headers={"Origin": origin})[0] == 403
    _, headers, _ = asgi_request(app, "GET", "/api/health", headers={"Origin": origin})
    assert "access-control-allow-origin" not in headers


@pytest.mark.parametrize("origin", OK)
def test_an_allowed_origin_does_not_bypass_any_other_check(tmp_path, csv_text, origin):
    app = make(tmp_path, csv_text)
    assert asgi_request(app, "POST", "/api/ingest", headers={"Origin": origin}, client=("203.0.113.9", 1))[0] == 403        # remote peer
    assert asgi_request(app, "POST", "/api/ingest", headers={"Origin": origin, "X-Forwarded-For": "1.2.3.4"})[0] == 403    # proxy header
    assert asgi_request(app, "POST", "/api/ingest", headers={"Origin": origin, "Host": "attacker.example"})[0] == 403       # Host
    tok = make(tmp_path / "t", csv_text, ingest_token="T0ken_for_tests-0123456789")
    assert asgi_request(tok, "POST", "/api/ingest", headers={"Origin": origin})[0] == 401                                    # token still required


def test_a_request_without_an_origin_header_is_unaffected(tmp_path, csv_text):
    """Non-browser clients (PowerShell, curl) send no Origin; the other guards decide, as before."""
    assert asgi_request(make(tmp_path, csv_text), "POST", "/api/ingest")[0] == 200


def test_the_operator_can_narrow_the_list_and_the_choice_is_respected(tmp_path, csv_text, monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:5173")
    s = load_settings()
    assert s.cors_origins == ("http://localhost:5173",)
    app = make(tmp_path, csv_text, cors_origins=s.cors_origins)        # test fixture settings + ONLY the origins that came from the environment
    assert asgi_request(app, "POST", "/api/ingest", headers={"Origin": "http://127.0.0.1:5173"})[0] == 403
    assert asgi_request(app, "POST", "/api/ingest", headers={"Origin": "http://localhost:5173"})[0] == 200
