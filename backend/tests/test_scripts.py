from datetime import datetime, timedelta

from scripts.analyze_freshness import FMT, analyze, overpass_gaps


def ts(*pairs):
    base = datetime(2026, 8, 1)
    return [(base + timedelta(hours=h, minutes=m)).strftime(FMT) for h, m in pairs]


def test_overpass_clustering_ignores_within_pass_spacing():
    t = ts((0, 0), (0, 5), (0, 20), (12, 0), (12, 10), (24, 30))
    assert overpass_gaps(t) == [700.0, 740.0]  # gaps between clusters only (end of cluster -> start of next)


def test_analyze_counts_normal_gaps_over_threshold_and_needs_enough_data():
    few = analyze(ts((0, 0), (12, 0), (24, 0)), 360)
    assert few["enough_data"] is False and "suggested_threshold" in few  # present but flagged not trustworthy
    many = analyze(ts(*[(12 * i, 0) for i in range(10)]), 360)
    assert many["enough_data"] and many["normal_gaps_over_threshold"] == 9 and many["suggested_threshold"] == 780
    assert analyze([], 360)["enough_data"] is False
