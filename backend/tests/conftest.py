"""All fixtures here are SYNTHETIC test data (tests/fixtures/SYNTHETIC_*). They are never real observations.

HERMETIC ENVIRONMENT (added in the FireWorks hardening round; every test runs inside it, no opt-in needed):
 * the real backend/.env is never read: app.config.BACKEND_DIR (where load_dotenv looks, and what relative DATABASE_PATH / boundary paths hang off)
   is pointed at an empty temporary folder, so neither a developer's .env nor backend/data/fire.db can be reached by accident;
 * every environment variable the application reads is removed first, so a value exported in your shell cannot change a result;
 * os.environ, the logging record factory / redaction registry are restored after each test, so nothing a test sets (including what load_dotenv
   injects) can leak into the next one: results do not depend on execution order;
 * after each test the real backend/.env and backend/data/ are checked for changes (name, size, modification time; the contents are never read).
Optional, to PROVE order independence:  FIREWORKS_TEST_ORDER=reverse  or  FIREWORKS_TEST_ORDER=shuffle:<seed>  python -m pytest"""
import logging
import os
import random
import re
import sys
from pathlib import Path
from unittest import mock

import httpx
import pytest
from fastapi.testclient import TestClient

import scripts.check_config      # imported here, BEFORE any patching, so their own BACKEND_DIR binding is the real one and can be patched and restored per test
import scripts.fetch_boundaries
import scripts.validate_boundaries
from app import config, logging_setup
from app.config import Settings
from app.firms_client import FirmsClient
from app.main import create_app

REAL_BACKEND_DIR = Path(config.__file__).resolve().parent.parent
# Every ALL-CAPS name in app/config.py: all the environment variables it reads (a few extra literals such as source IDs are harmless to clear).
CONFIG_ENV_NAMES = tuple(sorted(set(re.findall(r'"([A-Z][A-Z0-9_]{3,})"', Path(config.__file__).read_text(encoding="utf-8")))))
SCRIPT_MODULES = ("scripts.check_config", "scripts.fetch_boundaries", "scripts.validate_boundaries")


def isolate_environment(monkeypatch, backend_dir: Path) -> None:
    """Point the application at an empty backend folder and clear every variable it reads. Reused by tests/test_hermetic_environment.py."""
    for name in CONFIG_ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(config, "BACKEND_DIR", backend_dir)
    for mod in SCRIPT_MODULES:
        if mod in sys.modules and hasattr(sys.modules[mod], "BACKEND_DIR"):
            monkeypatch.setattr(sys.modules[mod], "BACKEND_DIR", backend_dir)


def _real_files_fingerprint() -> dict:
    """name -> (size, mtime_ns) of backend/.env and of the entries directly under backend/data. stat() only: the contents are never opened."""
    out = {}
    for p in [REAL_BACKEND_DIR / ".env", *sorted((REAL_BACKEND_DIR / "data").glob("*"))]:
        try:
            s = p.stat()
            out[p.name] = (s.st_size, s.st_mtime_ns)
        except OSError:
            pass
    return out


@pytest.fixture(autouse=True)
def _hermetic_environment(tmp_path_factory, monkeypatch):
    empty_backend = tmp_path_factory.mktemp("isolated_backend_dir")
    before = _real_files_fingerprint()
    factory, secrets, installed = logging.getLogRecordFactory(), set(logging_setup._SECRETS), logging_setup._INSTALLED
    http_levels = {n: logging.getLogger(n).level for n in ("httpx", "httpcore")}
    with mock.patch.dict(os.environ):                      # on exit os.environ is exactly what it was: removes anything load_dotenv() or a test added
        isolate_environment(monkeypatch, empty_backend)
        yield
    logging.setLogRecordFactory(factory)
    logging_setup._SECRETS.clear(); logging_setup._SECRETS.update(secrets); logging_setup._INSTALLED = installed
    for n, lvl in http_levels.items():
        logging.getLogger(n).setLevel(lvl)
    assert _real_files_fingerprint() == before, "a test touched the real backend/.env or backend/data/ (it must only ever use tmp_path)"


def pytest_collection_modifyitems(config, items):
    order = os.environ.get("FIREWORKS_TEST_ORDER", "")
    if order == "reverse":
        items.reverse()
    elif order.startswith("shuffle:"):
        random.Random(order.split(":", 1)[1]).shuffle(items)

FIXTURE = Path(__file__).parent / "fixtures" / "SYNTHETIC_viirs_sample.csv"
TEST_KEY = "TESTKEY_SYNTHETIC_0000"  # fake; not a real credential


def mk_settings(tmp_path, **kw) -> Settings:
    base = dict(
        map_key=TEST_KEY, database_path=str(tmp_path / "t.db"), sources=("VIIRS_NOAA20_NRT",), max_retries=2,
        provinces_enabled=False, ingest_min_interval_seconds=0, ingest_allowed_clients=("testclient", "127.0.0.1"), allowed_hosts=("testserver", "localhost", "127.0.0.1"),
    )
    base.update(kw)
    return Settings(**base)


def make_client_factory(handler):
    def factory(s: Settings) -> FirmsClient:
        return FirmsClient(s.map_key, s.base_url, transport=httpx.MockTransport(handler), sleep=lambda _: None)
    return factory


@pytest.fixture
def csv_text() -> str:
    return FIXTURE.read_text()


@pytest.fixture
def settings(tmp_path) -> Settings:
    return mk_settings(tmp_path)


@pytest.fixture
def api(settings, csv_text):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=csv_text)
    return TestClient(create_app(settings, make_client_factory(handler)))
