"""POST /api/ingest access control: optional bearer token, local-only guard, foreign Origin, rate limit. No secret may leak."""
import logging
import time
from dataclasses import replace

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import ConfigError, Settings, load_settings
from app.main import create_app
from tests.asgi_helpers import asgi_request
from tests.conftest import TEST_KEY, make_client_factory, mk_settings

TOKEN = "T0ken_for_tests-0123456789"   # synthetic; not a credential


def app_for(tmp_path, csv_text, **kw):
    s = replace(mk_settings(tmp_path), **kw)
    return s, create_app(s, make_client_factory(lambda r: httpx.Response(200, text=csv_text)))


def post(app, token=None, scheme="Bearer", **kw):
    h = {"Authorization": f"{scheme} {token}"} if token is not None else {}
    return asgi_request(app, "POST", "/api/ingest", headers={**h, **kw.pop("headers", {})}, **kw)


def test_token_is_required_when_configured(tmp_path, csv_text):
    _, app = app_for(tmp_path, csv_text, ingest_token=TOKEN)
    assert post(app)[0] == 401 and post(app, "wrong")[0] == 401 and post(app, TOKEN[:-1])[0] == 401 and post(app, TOKEN + "x")[0] == 401
    assert post(app, TOKEN, scheme="Basic")[0] == 401 and post(app, "")[0] == 401
    status, headers, _ = post(app)
    assert headers["www-authenticate"] == "Bearer"
    assert post(app, TOKEN)[0] == 200


def test_token_check_uses_constant_time_comparison(tmp_path, csv_text, monkeypatch):
    import app.main as m
    calls = []
    real = m.hmac.compare_digest
    monkeypatch.setattr(m.hmac, "compare_digest", lambda a, b: calls.append(1) or real(a, b))
    _, app = app_for(tmp_path, csv_text, ingest_token=TOKEN)
    post(app, "nope"); post(app, TOKEN)
    assert len(calls) == 2


def test_without_a_token_the_old_local_only_rules_still_apply(tmp_path, csv_text):
    _, app = app_for(tmp_path, csv_text)
    assert post(app)[0] == 200 and post(app, client=("203.0.113.9", 1))[0] == 403
    assert post(app, headers={"X-Forwarded-For": "1.2.3.4"})[0] == 403


def test_a_valid_token_does_not_open_a_remote_endpoint_by_itself(tmp_path, csv_text):
    _, app = app_for(tmp_path, csv_text, ingest_token=TOKEN)
    assert post(app, TOKEN, client=("203.0.113.9", 1))[0] == 403          # authenticated, but remote access was not enabled


def test_remote_access_needs_the_explicit_flag_and_still_the_token(tmp_path, csv_text):
    _, app = app_for(tmp_path, csv_text, ingest_token=TOKEN, ingest_allow_remote=True)
    remote = dict(client=("203.0.113.9", 1))
    assert post(app, **remote)[0] == 401 and post(app, "bad", **remote)[0] == 401
    assert post(app, TOKEN, **remote, headers={"X-Forwarded-For": "1.2.3.4"})[0] == 200   # behind a proxy is fine WITH the flag + token
    assert post(app, TOKEN, headers={"Origin": "https://evil.example"}, **remote)[0] == 403   # cross-site POSTs are always refused


def test_unsafe_combinations_are_rejected_by_config(monkeypatch):
    with pytest.raises(ConfigError, match="requires INGEST_TOKEN"):
        Settings(ingest_allow_remote=True).validate()
    for bad in ("short", "has space in token!!", "x" * 129):
        with pytest.raises(ConfigError):
            Settings(ingest_token=bad).validate()
    monkeypatch.setenv("INGEST_TOKEN", TOKEN); monkeypatch.setenv("INGEST_ALLOW_REMOTE", "true")
    s = load_settings()
    assert s.ingest_token == TOKEN and s.ingest_allow_remote and "T0ken" not in repr(s)    # repr hides the token


def test_token_never_appears_in_responses_logs_or_health(tmp_path, csv_text, caplog):
    caplog.set_level(logging.DEBUG)
    s, app = app_for(tmp_path, csv_text, ingest_token=TOKEN)
    c = TestClient(app)
    c.post("/api/ingest", headers={"Authorization": "Bearer " + TOKEN + "-wrong"})
    c.post("/api/ingest", headers={"Authorization": f"Bearer {TOKEN}"})
    logging.getLogger("x").warning("leak test %s", TOKEN)
    health = c.get("/api/health").json()
    assert health["ingest_protection"] == {"token_required": True, "remote_allowed": False, "min_interval_seconds": 0}
    blob = c.get("/api/health").text + c.get("/openapi.json").text + caplog.text
    assert TOKEN not in blob and "***" in caplog.text
    assert any("ingest rejected" in r.message for r in caplog.records)                      # failures are logged, without the value


def test_rate_limit_spaces_manual_triggers_but_not_failed_or_unauthorised_ones(tmp_path, csv_text):
    _, app = app_for(tmp_path, csv_text, ingest_token=TOKEN, ingest_min_interval_seconds=1)
    assert post(app, "wrong")[0] == 401                                  # unauthorised calls never consume the window
    assert post(app, TOKEN)[0] == 200
    status, headers, _ = post(app, TOKEN)
    assert status == 429 and int(headers["retry-after"]) >= 1
    time.sleep(1.1)
    assert post(app, TOKEN)[0] == 200


def test_missing_key_is_reported_before_the_rate_limit_window_is_spent(tmp_path, csv_text):
    _, app = app_for(tmp_path, csv_text, map_key="", ingest_min_interval_seconds=60)
    assert post(app)[0] == 503 and post(app)[0] == 503                  # still 503, not 429


def test_scheduler_and_cli_paths_are_not_subject_to_the_endpoint_limit(tmp_path, csv_text):
    from app.scheduler import IngestScheduler
    s, app = app_for(tmp_path, csv_text, ingest_min_interval_seconds=3600)
    assert post(app)[0] == 200 and post(app)[0] == 429
    time.sleep(1.1)   # timestamps have 1 s resolution; the scheduler's own "someone just ingested" guard (interval/2) must not apply here
    sch = IngestScheduler(s, make_client_factory(lambda r: httpx.Response(200, text=csv_text)), interval_seconds=0.0001)
    assert sch.tick() in ("ok", "partial")                              # the scheduler is a separate, internal path
    assert post(app)[0] == 429                                          # ...and the endpoint window (3600 s) is still closed
