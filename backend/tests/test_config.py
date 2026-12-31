import pytest

from app.config import ConfigError, Settings, load_settings, parse_area


def ok(**kw):
    return Settings(**kw).validate()


def test_defaults_valid():
    assert ok().day_range == 2


@pytest.mark.parametrize("kw", [
    dict(timeout_seconds=0), dict(timeout_seconds=float("nan")), dict(timeout_seconds=500),
    dict(max_retries=-1), dict(max_retries=99), dict(stale_after_minutes=0), dict(day_range=0), dict(day_range=6),
    dict(sources=()), dict(sources=("MODIS_NRT",)), dict(area="1,2,3"), dict(area="a,b,c,d"),
    dict(area="100,-5,95,5"), dict(area="95,5,141,-5"), dict(area="-181,-5,141,5"), dict(area="95,-91,141,5"),
    dict(area="nan,-5,141,5"), dict(busy_timeout_ms=1), dict(ingest_lock_ttl_minutes=0),
    dict(base_url="http://evil.example/api"), dict(base_url="ftp://x"),
    dict(map_key="abc/def?x=1"), dict(map_key="short"),
])
def test_invalid_config_rejected(kw):
    with pytest.raises(ConfigError):
        ok(**kw)


def test_valid_variants():
    assert ok(area="-180,-90,180,90", max_retries=0, day_range=5).day_range == 5
    assert ok(base_url="http://127.0.0.1:9999/api/area/csv")
    assert ok(map_key="PASTE_YOUR_KEY_HERE").key_configured is False


def test_env_parsing_errors(monkeypatch):
    monkeypatch.setenv("FIRMS_MAX_RETRIES", "lots")
    with pytest.raises(ConfigError):
        load_settings()
    monkeypatch.setenv("FIRMS_MAX_RETRIES", "3")
    monkeypatch.setenv("FIRMS_DAY_RANGE", "9")
    with pytest.raises(ConfigError):
        load_settings()


def test_repr_hides_key():
    assert "TESTKEY" not in repr(Settings(map_key="TESTKEY_SYNTHETIC_0000"))


def test_parse_area():
    assert parse_area("95,-11.5,141.5,6.5") == (95, -11.5, 141.5, 6.5)
