"""Configuration and endpoint hardening added in v3. SYNTHETIC; no network."""
from dataclasses import replace

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import ConfigError, Settings
from app.main import create_app
from tests.asgi_helpers import asgi_request
from tests.conftest import make_client_factory, mk_settings
from tests.test_source_status import csv_ago

TOKEN = "T0ken_for_tests-0123456789"


@pytest.mark.parametrize("url", [
    "https://user:pass@firms.example/api/area/csv",          # credentials in the URL
    "https://user@firms.example/api/area/csv",
    "https://firms.example/api/area/csv?debug=1",            # query string
    "https://firms.example/api/area/csv#frag",               # fragment
    "http://firms.example/api/area/csv",                     # plain http to a non-loopback host: the key would travel in clear text
    "http://127.0.0.1.evil.example/api",                     # look-alike of a loopback host
    "http://localhost@evil.example/api",                     # userinfo trick
    "ftp://firms.example/x", "https://", "https:///path", "firms.example/api", "",
])
def test_unsafe_firms_base_urls_are_refused(url):
    with pytest.raises(ConfigError):
        replace(Settings(), base_url=url).validate()


@pytest.mark.parametrize("url", ["https://firms.modaps.eosdis.nasa.gov/api/area/csv", "https://mirror.example:8443/api/area/csv",
                                 "http://127.0.0.1:8765/api/area/csv", "http://localhost:8765/api/area/csv"])
def test_https_and_loopback_test_servers_are_accepted(url):
    assert replace(Settings(), base_url=url).validate().base_url == url


def remote_app(tmp_path):
    s = replace(mk_settings(tmp_path), ingest_allow_remote=True, ingest_token=TOKEN)
    return create_app(s, make_client_factory(lambda r: httpx.Response(200, text=csv_ago(20))))


def test_remote_mode_never_trusts_proxy_headers_the_token_is_the_only_gate(tmp_path):
    app = remote_app(tmp_path)
    spoof = {"X-Forwarded-For": "127.0.0.1", "X-Real-IP": "127.0.0.1", "Forwarded": "for=127.0.0.1", "Host": "localhost"}
    assert asgi_request(app, "POST", "/api/ingest", headers=spoof, client=("203.0.113.9", 1))[0] == 401          # claiming to be local buys nothing
    assert asgi_request(app, "POST", "/api/ingest", headers={**spoof, "Authorization": "Bearer wrong-token-value-0000"}, client=("203.0.113.9", 1))[0] == 401
    ok = asgi_request(app, "POST", "/api/ingest", headers={**spoof, "Authorization": f"Bearer {TOKEN}"}, client=("203.0.113.9", 1))[0]
    assert ok == 200                                                                                          # with the token, a remote peer is accepted
    assert asgi_request(app, "POST", "/api/ingest", headers={"Authorization": f"Bearer {TOKEN}", "Origin": "https://evil.example"}, client=("203.0.113.9", 1))[0] in (403, 429)


def test_remote_ingest_cannot_be_enabled_without_a_token():
    with pytest.raises(ConfigError):
        replace(Settings(), ingest_allow_remote=True, ingest_token="").validate()


def test_the_key_is_absent_from_every_parameterless_GET_route(tmp_path):
    """Walks the real route table (OpenAPI), not a hand-written list, so a new endpoint is covered automatically."""
    s = mk_settings(tmp_path, sources=("VIIRS_NOAA20_NRT",))
    c = TestClient(create_app(s, make_client_factory(lambda r: httpx.Response(200, text=csv_ago(20)))))
    c.post("/api/ingest")
    paths = [p for p, ops in c.get("/openapi.json").json()["paths"].items() if "get" in ops and "{" not in p]
    assert len(paths) >= 10
    for p in paths:
        r = c.get(p)
        assert s.map_key not in r.text and s.map_key not in str(r.headers), p
        assert r.status_code < 500, (p, r.status_code)
