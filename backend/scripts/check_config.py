"""Where do FIRMS_MAP_KEY and INGEST_TOKEN come from? Answers WITHOUT ever printing a value (not even its length or last characters).

    cd backend && python -m scripts.check_config

Why this exists: python-dotenv does NOT override variables that already exist in the process environment (standard, deliberate
behaviour). If your PowerShell session has FIRMS_MAP_KEY set, that value silently wins over backend\\.env, so editing the file
seems to change nothing. This tool shows which source is in effect and whether the two disagree. Never paste a key anywhere to debug.
Exit code 0 = FIRMS_MAP_KEY is configured and well-formed; 1 = it is missing, a placeholder or malformed.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import dotenv_values

from app.config import BACKEND_DIR, KEY_RE

PLACEHOLDER = "PASTE_YOUR_KEY_HERE"


def _describe(v: str | None) -> str:
    if v is None:
        return "not set"
    if v.strip() == "":
        return "set but EMPTY"
    if v.strip() == PLACEHOLDER:
        return "placeholder (not a real key)"
    return "set"


def diagnose(environ=None, env_file: Path | None = None) -> tuple[list[str], int]:
    environ = os.environ if environ is None else environ
    env_file = Path(env_file) if env_file else BACKEND_DIR / ".env"
    file_vals = dict(dotenv_values(env_file)) if env_file.is_file() else {}
    out = [f".env file : {'found' if env_file.is_file() else 'NOT found'} ({env_file.name} in the backend folder)"]
    code = 0
    for name in ("FIRMS_MAP_KEY", "INGEST_TOKEN"):
        in_proc, in_file = name in environ, name in file_vals
        proc, filev = environ.get(name), file_vals.get(name)
        effective = "process environment" if in_proc else (".env file" if in_file else "none")
        out.append(f"{name}: process environment = {_describe(proc)} | .env = {_describe(filev)} | in effect: {effective}")
        if in_proc and in_file and (proc or "").strip() != (filev or "").strip():
            out.append(f"  WARNING: the two values are DIFFERENT and the process environment wins, so the value in .env is being ignored.")
            out.append(f"  Fix for this PowerShell session only:  Remove-Item Env:{name} -ErrorAction SilentlyContinue")
            out.append(f"  (this does not touch .env or any permanent Windows setting; then restart the backend)")
        elif in_proc and in_file:
            out.append("  note: both sources are set and identical.")
        value = (proc if in_proc else filev) or ""
        if name == "FIRMS_MAP_KEY":
            if value.strip() in ("", PLACEHOLDER):
                out.append("  PROBLEM: no usable key is in effect.")
                code = 1
            elif not KEY_RE.match(value.strip()):
                out.append("  PROBLEM: the key in effect has an unexpected format (8-128 chars of A-Z a-z 0-9 _ -).")
                code = 1
            else:
                out.append("  key format: OK (this checks the shape only, not that NASA accepts it: run  python -m scripts.verify_live)")
        elif value.strip() == "":
            out.append("  (optional) no token in effect: POST /api/ingest stays local-only.")
    out.append("To see whether a variable is set in the current PowerShell session (prints True/False, never the value):")
    out.append("  Test-Path Env:FIRMS_MAP_KEY")
    return out, code


def main() -> int:
    lines, code = diagnose()
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main())
