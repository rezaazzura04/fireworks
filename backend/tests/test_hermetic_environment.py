"""Priority 1: the suite must not depend on the machine it runs on. ORIGIN: added in the FireWorks hardening round (not in the V3 repository suite).
Some of these tests come in LEAK-DETECTOR pairs (a polluter and a detector): they are meaningful only because the suite can be run in reverse/shuffled order
(FIREWORKS_TEST_ORDER, see tests/conftest.py). Nothing here reads the real backend/.env or backend/data."""
import logging
import os
import re
from pathlib import Path
from unittest import mock

from app import config, logging_setup
from app.config import Settings, load_settings
from tests.conftest import CONFIG_ENV_NAMES, REAL_BACKEND_DIR, isolate_environment

REAL_ROOT = REAL_BACKEND_DIR.parent


def test_the_application_is_pointed_at_an_empty_folder_not_at_the_real_backend():
    assert config.BACKEND_DIR != REAL_BACKEND_DIR and not (config.BACKEND_DIR / ".env").exists() and list(config.BACKEND_DIR.iterdir()) == []


def test_default_database_and_boundary_paths_cannot_reach_the_real_data_folder():
    s = Settings()
    assert REAL_BACKEND_DIR not in s.db_file.parents and s.db_file.parent == config.BACKEND_DIR / "data"
    assert REAL_BACKEND_DIR not in s.province_file.parents


def test_load_settings_looks_for_dotenv_only_in_the_isolated_folder(monkeypatch):
    seen = []
    real = config.load_dotenv
    monkeypatch.setattr(config, "load_dotenv", lambda path=None, *a, **k: (seen.append(Path(path)), real(path, *a, **k))[1])
    load_settings()
    assert seen == [config.BACKEND_DIR / ".env"] and REAL_BACKEND_DIR not in seen[0].parents


def test_a_variable_exported_in_the_shell_cannot_change_a_result(monkeypatch, tmp_path):
    for name in ("FIRMS_MAP_KEY", "SCHEDULER_ENABLED", "STALE_AFTER_MINUTES", "DATABASE_PATH", "INGEST_TOKEN", "FIRMS_AREA"):
        monkeypatch.setenv(name, "1")                  # simulate a polluted shell AFTER the autouse fixture ran ...
    isolate_environment(monkeypatch, tmp_path)         # ... and apply the same isolation step again
    s = load_settings()
    assert not s.scheduler_enabled and s.map_key == "" and s.ingest_token == "" and s.stale_after_minutes == Settings().stale_after_minutes
    assert s.database_path == Settings().database_path


def test_a_dotenv_in_the_isolated_folder_IS_read_so_the_isolation_is_not_just_blindness():
    (config.BACKEND_DIR / ".env").write_text("SCHEDULER_ENABLED=true\nSTALE_AFTER_MINUTES=777\n")
    s = load_settings()
    assert s.scheduler_enabled is True and s.stale_after_minutes == 777


# ---- leak-detector pair 1: load_dotenv() writes into os.environ ----
def test_polluter_dotenv_injects_into_the_process_environment():
    (config.BACKEND_DIR / ".env").write_text("SCHEDULER_ENABLED=true\nINGEST_INTERVAL_MINUTES=7\n")
    load_settings()
    assert os.environ.get("SCHEDULER_ENABLED") == "true"


def test_detector_nothing_from_a_previous_test_remains_in_the_environment():
    assert [n for n in CONFIG_ENV_NAMES if n in os.environ] == []


# ---- leak-detector pair 1b: a variable that is NOT one the application reads (the start-of-test clearing cannot heal it; only the end-of-test restore can) ----
def test_polluter_sets_an_arbitrary_process_variable():
    os.environ["FIREWORKS_POLLUTION_MARKER"] = "left-behind"


def test_detector_an_arbitrary_variable_does_not_survive_its_test():
    assert "FIREWORKS_POLLUTION_MARKER" not in os.environ


# ---- leak-detector pair 2: global logging redaction state ----
def test_polluter_registers_a_secret_and_replaces_the_log_record_factory():
    logging_setup.install_redaction("polluter-secret-value-123")
    assert "polluter-secret-value-123" in logging_setup._SECRETS


def test_detector_logging_state_starts_clean():
    assert "polluter-secret-value-123" not in logging_setup._SECRETS


def test_the_environment_guard_really_undoes_changes():
    """The mechanism the fixture uses, shown directly: what a block adds to os.environ disappears when it ends."""
    with mock.patch.dict(os.environ):
        os.environ["SCHEDULER_ENABLED"] = "true"
    assert "SCHEDULER_ENABLED" not in os.environ


def test_every_name_in_env_example_is_cleared_by_the_isolation():
    names = {m.group(1) for m in re.finditer(r"^#?\s*([A-Z][A-Z0-9_]{3,})=", (REAL_ROOT / ".env.example").read_text(), re.M)}
    assert names and names <= set(CONFIG_ENV_NAMES), f"not isolated: {sorted(names - set(CONFIG_ENV_NAMES))}"


def test_secrets_never_appear_in_settings_representations():
    s = Settings(map_key="0f1e2d3c4b5a6978" + "8796a5b4c3d2e1f0", ingest_token="synthetic-token-for-repr-test-0001")
    shown = repr(s) + str(s) + f"{s}" + f"{s!r}"
    assert "0f1e2d3c4b5a6978" not in shown and "synthetic-token-for-repr-test" not in shown


def test_redaction_removes_a_registered_secret_from_any_logger(caplog):
    secret = "registered-secret-value-0001"
    logging_setup.install_redaction(secret)
    with caplog.at_level(logging.INFO):
        logging.getLogger("anything.at.all").info("calling https://x/%s/y with key %s", secret, secret)
    assert secret not in caplog.text and "***" in caplog.text
