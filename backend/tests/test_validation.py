"""Row-level validation in parse_csv. SYNTHETIC rows only."""
from datetime import datetime, timezone

import pytest

from app.firms_client import FirmsFormatError, parse_csv

HEADER = "latitude,longitude,bright_ti4,scan,track,acq_date,acq_time,satellite,instrument,confidence,version,bright_ti5,frp,daynight\n"
NOW = datetime(2026, 10, 24, tzinfo=timezone.utc)
SRC = "VIIRS_NOAA20_NRT"


def row(lat="-2.1", lon="113.6", b4="340.1", date="2026-08-28", time="0112", sat="N20", inst="VIIRS",
        conf="h", b5="300.2", frp="42.6", dn="D"):
    return f"{lat},{lon},{b4},0.4,0.4,{date},{time},{sat},{inst},{conf},2.0NRT,{b5},{frp},{dn}\n"


def parse(*rows):
    return parse_csv(HEADER + "".join(rows), SRC, now=NOW)


def test_valid_row():
    r = parse(row())
    assert (len(r.rows), r.rejected) == (1, 0)
    o = r.rows[0]
    assert (o.acq_datetime_utc, o.confidence, o.frp_mw, o.daynight) == ("2026-08-28T01:12:00Z", "h", 42.6, "D")


@pytest.mark.parametrize("kw", [
    dict(lat="nan"), dict(lat="NaN"), dict(lon="inf"), dict(lon="-inf"), dict(lat="Infinity"),
    dict(frp="nan"), dict(frp="inf"), dict(frp="-inf"), dict(b4="nan"), dict(b5="inf"),
    dict(lat="1e999"), dict(lat="1_0"), dict(lat="0x10"), dict(frp="abc"),
])
def test_non_finite_and_non_numeric_rejected(kw):
    r = parse(row(**kw))
    assert (len(r.rows), r.rejected) == (0, 1)


@pytest.mark.parametrize("kw", [
    dict(lat="90.0001"), dict(lat="-91"), dict(lon="180.5"), dict(lon="-181"), dict(frp="-0.1"),
])
def test_range_checks_retained(kw):
    assert parse(row(**kw)).rejected == 1


@pytest.mark.parametrize("kw", [
    dict(date="2026-13-01"), dict(date="2026-02-30"), dict(date="2026/08/28"), dict(date="28-08-2026"),
    dict(date=""), dict(time=""), dict(time="2400"), dict(time="2461"), dict(time="1260"), dict(time="12:30"),
    dict(time="-100"), dict(time="12345"), dict(date="2011-12-31"), dict(date="2026-10-27"),  # future (> now+1d)
])
def test_invalid_timestamps_rejected(kw):
    assert parse(row(**kw)).rejected == 1


def test_timestamp_edges_accepted():
    r = parse(row(time="0"), row(time="2359", date="2026-08-27"), row(time="7"), row(date="2026-10-25", time="0000"))
    assert [o.acq_datetime_utc for o in r.rows] == [
        "2026-08-28T00:00:00Z", "2026-08-27T23:59:00Z", "2026-08-28T00:07:00Z", "2026-10-25T00:00:00Z"]


@pytest.mark.parametrize("conf", ["x", "80", "high", "low", "0", "hh", "100"])
def test_invalid_confidence_rejected(conf):
    assert parse(row(conf=conf)).rejected == 1


@pytest.mark.parametrize("conf,expected", [("l", "l"), ("n", "n"), ("h", "h"), ("H", "h"), ("", None)])
def test_confidence_accepted_or_missing(conf, expected):
    r = parse(row(conf=conf))
    assert r.rejected == 0 and r.rows[0].confidence == expected


def test_optional_fields_may_be_missing():
    r = parse(row(frp="", conf="", dn="", inst="", b4="", b5=""))
    o = r.rows[0]
    assert r.rejected == 0
    assert (o.frp_mw, o.confidence, o.daynight, o.instrument, o.bright_ti4, o.bright_ti5) == (None,) * 6


@pytest.mark.parametrize("kw", [dict(lat=""), dict(lon=""), dict(sat=""), dict(sat="N 20"), dict(dn="X")])
def test_required_fields_cannot_be_missing_or_malformed(kw):
    assert parse(row(**kw)).rejected == 1


def test_short_and_long_rows_rejected():
    r = parse("1.0,2.0,3\n", row() .rstrip("\n") + ",EXTRA\n")
    assert (len(r.rows), r.rejected) == (0, 2)


def test_mixed_rows_are_isolated():
    r = parse(row(), row(lat="nan"), row(lat="-3.0"), row(conf="zz"))
    assert (len(r.rows), r.rejected) == (2, 2)


def test_unsupported_source_and_non_csv():
    with pytest.raises(FirmsFormatError):
        parse_csv(HEADER + row(), "MODIS_NRT", now=NOW)
    with pytest.raises(FirmsFormatError):
        parse_csv("Invalid MAP_KEY.", SRC)
