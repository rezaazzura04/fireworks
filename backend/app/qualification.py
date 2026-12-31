"""Explicit pass/fail criteria for a province boundary file (used by scripts.validate_boundaries and tests).

A file PASSES only if ALL of these hold (every violated rule is listed in `failures`):
  1. feature count == expected (default 38) and the unique names equal the 38 expected province names;
  2. NO control point is attributed to a WRONG province;
  3. every non-coastal control point is attributed correctly (unmatched is a failure);
  4. at least `min_correct` of the 41 control points are correct (default 38) - so a file that matches nothing never passes;
  5. the 3 known coastal points (Jayapura, Ambon, Bengkulu; simplified coasts miss them by 0.1-2.4 km) may be unmatched
     in strict mode; with snap >= 3 km they must be correct;
  6. every open-sea point stays unattributed.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .boundaries import Boundaries
from .control_points import CONTROL_POINTS, EXPECTED_PROVINCES, OPEN_SEA, norm

COASTAL_SNAP_KM = 3.0  # the known coastal misses are <= 2.4 km, so a tolerance >= 3 km must fix them
DEFAULT_MIN_CORRECT = 38


@dataclass
class Qualification:
    passed: bool
    failures: list[str] = field(default_factory=list)
    stats: dict = field(default_factory=dict)


def _few(items, n=6) -> str:
    items = sorted(items)
    return ", ".join(items[:n]) + (f" (+{len(items) - n} more)" if len(items) > n else "")


def qualify(b: Boundaries, expected_features: int = 38, min_correct: int = DEFAULT_MIN_CORRECT) -> Qualification:
    fails: list[str] = []
    if len(b.names) != expected_features:
        fails.append(f"expected {expected_features} features, found {len(b.names)}")
    have, want = {norm(n) for n in b.names}, {norm(n) for n in EXPECTED_PROVINCES}
    if len(have) != len(b.names):
        fails.append("province names are not unique after normalisation")
    if expected_features == 38 and have != want:
        missing = [n for n in EXPECTED_PROVINCES if norm(n) not in have]
        extra = [n for n in b.names if norm(n) not in want]
        if missing:
            fails.append(f"missing expected provinces: {_few(missing)}")
        if extra:
            fails.append(f"unexpected province names: {_few(extra)}")

    got = b.attribute_many([(la, lo) for _, la, lo, _, _ in CONTROL_POINTS])
    correct, wrong, unmatched_coastal, unmatched_other = 0, [], [], []
    for (name, _, _, expected, coastal), g in zip(CONTROL_POINTS, got):
        if g is not None and norm(g) == norm(expected):
            correct += 1
        elif g is not None:
            wrong.append(f"{name} -> {g} (expected {expected})")
        elif coastal:
            unmatched_coastal.append(name)
        else:
            unmatched_other.append(name)
    if wrong:
        fails.append(f"{len(wrong)} control point(s) attributed to the WRONG province: {_few(wrong, 4)}")
    if unmatched_other:
        fails.append(f"{len(unmatched_other)} non-coastal control point(s) not attributed: {_few(unmatched_other)}")
    if unmatched_coastal and b.snap_km >= COASTAL_SNAP_KM:
        fails.append(f"coastal control point(s) unmatched although snap is {b.snap_km:g} km (>= {COASTAL_SNAP_KM:g}): {_few(unmatched_coastal)}")
    if correct < min_correct:
        fails.append(f"only {correct} of {len(CONTROL_POINTS)} control points correct (minimum {min_correct})")

    sea = b.attribute_many([(la, lo) for _, la, lo in OPEN_SEA])
    sea_hits = [f"{n} -> {s}" for (n, _, _), s in zip(OPEN_SEA, sea) if s is not None]
    if sea_hits:
        fails.append(f"{len(sea_hits)} open-sea point(s) attributed to land: {_few(sea_hits, 3)}")

    stats = {"features": len(b.names), "control_points": len(CONTROL_POINTS), "correct": correct, "wrong": len(wrong),
             "unmatched_coastal": len(unmatched_coastal), "unmatched_other": len(unmatched_other),
             "sea_points": len(OPEN_SEA), "sea_matched": len(sea_hits), "repaired": b.repaired, "vertices": b.vertices}
    return Qualification(not fails, fails, stats)
