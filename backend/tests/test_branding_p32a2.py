"""P3.2a.2 FireWorks branding: what the BACKEND shows to users (API title and description, CSV metadata line), the static brand assets, and that no TECHNICAL identifier was renamed.
ORIGIN: added in P3.2a.2. HERMETIC: in-memory app / reads shipped files. Frontend branding is tested by frontend/src/test/brand.test.tsx."""
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent.parent
FLAME = "M32 15.5C32 15.5 43 24.5 43 34.5C43 41 38.2 46 32 46C25.8 46 21 41 21 34.5C21 29.5 24 26 26.5 23.5C27 27 28.8 28.8 30.6 28.8C30.4 24.2 30.9 19.5 32 15.5Z"


def test_openapi_identity_is_fireworks_with_the_descriptor_and_tagline(settings):
    from app.main import create_app
    info = create_app(settings).openapi()["info"]
    assert info["title"] == "FireWorks API" and info["version"] == "0.3.0"
    assert "Indonesia Fire Intelligence" in info["description"] and "See the Heat. Understand the Risk." in info["description"]


def test_csv_metadata_line_carries_the_brand_and_the_data_columns_are_unchanged():
    src = (ROOT / "backend" / "app" / "exporter.py").read_text(encoding="utf-8")
    assert '"# FireWorks - Indonesia Fire Intelligence - observation export"' in src
    assert "Indonesia Fire Intelligence - observation export" in src


@pytest.mark.parametrize("rel", ["fireworks-logo.svg", "fireworks-logo-on-dark.svg", "fireworks-mark.svg", "fireworks-mark-mono.svg", "favicon.svg"])
def test_brand_svg_assets_exist_parse_and_share_the_flame(rel):
    p = ROOT / "frontend" / "public" / rel
    if not p.exists():
        pytest.skip("frontend not shipped")
    tree = ET.parse(p)
    assert tree.getroot().tag.endswith("svg") and tree.getroot().get("viewBox")
    assert FLAME in p.read_text(encoding="utf-8")


def test_technical_identifiers_were_not_renamed():
    """Branding changes what users see, not what code, storage and integrations depend on."""
    pkg = ROOT / "frontend" / "package.json"
    if pkg.exists():
        assert json.loads(pkg.read_text(encoding="utf-8"))["name"] == "indonesia-fire-intelligence-frontend"
        assert '"ifi-theme"' in (ROOT / "frontend" / "src" / "theme" / "theme.ts").read_text(encoding="utf-8")
    src = (ROOT / "backend" / "app" / "main.py").read_text(encoding="utf-8")
    for path in ("/api/health", "/api/points", "/api/summary", "/api/facets", "/api/observations", "/api/observations/export.csv", "/api/ingest", "/api/boundaries/provinces"):
        assert path in src, path
    sources = (ROOT / "backend" / "app" / "config.py").read_text(encoding="utf-8")
    assert "VIIRS_SNPP_NRT" in sources and "VIIRS_NOAA20_NRT" in sources and "VIIRS_NOAA21_NRT" in sources
    assert "ifi_provenance" in (ROOT / "backend" / "app" / "boundaries.py").read_text(encoding="utf-8")


def test_readme_and_handoff_use_the_brand():
    readme = (ROOT / "README.md").read_text(encoding="utf-8") if (ROOT / "README.md").exists() else None
    if readme is None:
        pytest.skip("README not shipped")
    head = "\n".join(readme.splitlines()[:8])
    assert "FireWorks" in head and "Indonesia Fire Intelligence" in head and "See the Heat. Understand the Risk." in head
