"""scripts.check_config: shows which source wins WITHOUT printing any secret. Fake values only."""
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.check_config import diagnose

KEY_A, KEY_B, TOK = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", "BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB", "TokenTokenToken0123456789"


def envfile(tmp_path, text):
    p = tmp_path / ".env"
    p.write_text(text)
    return p


def test_process_environment_wins_and_the_difference_is_reported(tmp_path):
    lines, code = diagnose({"FIRMS_MAP_KEY": KEY_A}, envfile(tmp_path, f"FIRMS_MAP_KEY={KEY_B}\n"))
    text = "\n".join(lines)
    assert code == 0 and "in effect: process environment" in text and "DIFFERENT" in text
    assert "Remove-Item Env:FIRMS_MAP_KEY -ErrorAction SilentlyContinue" in text and "does not touch .env" in text


def test_dotenv_is_used_when_the_process_has_no_value(tmp_path):
    lines, code = diagnose({}, envfile(tmp_path, f"FIRMS_MAP_KEY={KEY_B}\n"))
    assert code == 0 and "in effect: .env file" in "\n".join(lines) and "DIFFERENT" not in "\n".join(lines)


def test_an_empty_process_variable_still_shadows_the_file(tmp_path):
    """python-dotenv treats an existing-but-empty variable as 'already set' too: the .env value is then NOT used."""
    lines, code = diagnose({"FIRMS_MAP_KEY": ""}, envfile(tmp_path, f"FIRMS_MAP_KEY={KEY_B}\n"))
    assert code == 1 and "in effect: process environment" in "\n".join(lines)


def test_placeholder_missing_and_malformed_keys_fail(tmp_path):
    assert diagnose({}, envfile(tmp_path, "FIRMS_MAP_KEY=PASTE_YOUR_KEY_HERE\n"))[1] == 1
    assert diagnose({}, tmp_path / "does-not-exist.env")[1] == 1
    assert diagnose({"FIRMS_MAP_KEY": "bad key!"}, tmp_path / "x.env")[1] == 1


@pytest.mark.parametrize("environ,filetext", [
    ({"FIRMS_MAP_KEY": KEY_A, "INGEST_TOKEN": TOK}, f"FIRMS_MAP_KEY={KEY_B}\nINGEST_TOKEN={TOK}x\n"),
    ({}, f"FIRMS_MAP_KEY={KEY_B}\nINGEST_TOKEN={TOK}\n"),
    ({"FIRMS_MAP_KEY": "bad key!"}, ""),
])
def test_no_secret_value_ever_appears_in_the_output(tmp_path, environ, filetext):
    lines, _ = diagnose(environ, envfile(tmp_path, filetext))
    blob = "\n".join(lines)
    for secret in (KEY_A, KEY_B, TOK, "bad key!"):
        assert secret not in blob                                      # the value itself
    for secret in (KEY_A, KEY_B, TOK):
        assert secret[-4:] not in blob and secret[:4] not in blob      # not even its first or last characters


def test_the_command_line_entry_point_runs_and_is_quiet_about_secrets(tmp_path):
    backend = Path(__file__).resolve().parent.parent
    r = subprocess.run([sys.executable, "-m", "scripts.check_config"], cwd=backend, capture_output=True, text=True,
                       env={"PATH": "", "FIRMS_MAP_KEY": KEY_A, "PYTHONPATH": str(backend), "SYSTEMROOT": "C:\\Windows"} if sys.platform == "win32"
                       else {"PATH": "/usr/bin:/bin", "FIRMS_MAP_KEY": KEY_A, "PYTHONPATH": str(backend)})
    assert r.returncode in (0, 1) and KEY_A not in r.stdout + r.stderr and "FIRMS_MAP_KEY: process environment = set" in r.stdout
