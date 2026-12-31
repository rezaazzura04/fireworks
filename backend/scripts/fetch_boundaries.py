"""Download the evaluated 38-province GeoJSON to backend/data/boundaries/ (run on your own machine).
    python -m scripts.fetch_boundaries --accept-terms
Verifies the pinned SHA-256, then validates it with the production loader. See data/boundaries/README.md."""
from __future__ import annotations

import argparse
import hashlib
import sys
import urllib.request
from pathlib import Path

from app.boundaries import BoundaryError, Boundaries
from app.config import BACKEND_DIR

URL = "https://raw.githubusercontent.com/denyherianto/indonesia-geojson-topojson-maps-with-38-provinces/main/GeoJSON/indonesia-38-provinces.geojson"
SHA256 = "97f23f738c7aa66836b971d76381c009a34c6aaefe9c982e85f060e678402027"
DEST = BACKEND_DIR / "data" / "boundaries" / "indonesia-38-provinces.geojson"
WARNING = """This dataset is stated as CC BY 4.0 by its repository, but the repository also says the boundaries may derive from third-party
sources and refers to a SOURCE.md that does not exist. Upstream terms are unknown. Credit the source, and verify rights before commercial or
published use (or replace it with an official boundary file)."""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--accept-terms", action="store_true", help="confirm you read the provenance warning")
    ap.add_argument("--no-verify", action="store_true", help="skip the pinned hash check (e.g. upstream updated the file)")
    a = ap.parse_args()
    print(WARNING)
    if not a.accept_terms:
        print("\nRe-run with --accept-terms to download.")
        return 2
    with urllib.request.urlopen(URL, timeout=60) as r:  # noqa: S310 - fixed https URL
        raw = r.read()
    got = hashlib.sha256(raw).hexdigest()
    if got != SHA256 and not a.no_verify:
        print(f"SHA-256 mismatch: expected {SHA256[:16]}..., got {got[:16]}... (upstream changed?). Inspect it, then use --no-verify.")
        return 1
    DEST.parent.mkdir(parents=True, exist_ok=True)
    tmp = DEST.with_suffix(".tmp")
    tmp.write_bytes(raw)
    try:
        b = Boundaries.from_file(tmp)
    except BoundaryError as exc:
        tmp.unlink()
        print(f"Downloaded file failed validation: {exc}")
        return 1
    tmp.replace(DEST)
    print(f"OK: {DEST} - {len(b.names)} provinces, {b.repaired} geometries repaired in memory, version {b.version}")
    print("Restart the backend: stored detections are attributed automatically at startup.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
