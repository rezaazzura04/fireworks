"""P2.1: SQLite WAL correctness of scripts/diagnose_source_quality.py. ORIGIN: added in the P2.1 round (replaces two P2 tests that accepted the old behaviour, see docs/TESTS.md).
SYNTHETIC databases in tmp_path only. The rule under test: committed WAL transactions are NEVER silently ignored, and the original database is NEVER modified."""
import json
import threading
import time
from pathlib import Path

import pytest

import sqlite3
from scripts import diagnose_source_quality as dq
from tests.test_diagnose_source_quality import N20, make_db, row, synthetic_rows, tree_state


def writer_with_uncheckpointed_rows(path: Path, extra: int = 7):
    """A writer connection that commits `extra` rows and leaves them ONLY in the -wal file (auto-checkpoint off, connection kept open).
    Returns (writer, base_count). Asserts the two preconditions that make the tests meaningful."""
    w = sqlite3.connect(path)
    w.execute("PRAGMA wal_autocheckpoint=0")
    base = w.execute("select count(*) from observations").fetchone()[0]
    w.executemany("INSERT INTO observations (source,satellite,instrument,acq_datetime_utc,latitude,longitude,frp_mw,confidence,daynight,bright_ti4,bright_ti5,first_ingested_at,province,province_ver) "
                  "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", [row(N20, "N20", "2026-10-27T01:00:00Z", 30.0 + i, 100.0, 1.0, "n", 330.0) for i in range(extra)])
    w.commit()
    wal = Path(str(path) + "-wal")
    assert wal.exists() and wal.stat().st_size > 0, "precondition: the committed rows must sit in the -wal file"
    stale = sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True).execute("select count(*) from observations").fetchone()[0]
    assert stale == base, "precondition: the main file alone must NOT contain the committed rows (otherwise these tests prove nothing)"
    return w, base


def state(folder: Path, *names):
    return {n: (folder / n).read_bytes() if (folder / n).exists() else None for n in names}


def run_json(args, capsys):
    code = dq.main(args + ["--json"])
    out = capsys.readouterr()
    return code, (json.loads(out.out) if out.out.strip() else None), out.err


def total_rows(report):
    return sum(s["rows"] for s in report["sources"].values())


def test_default_mode_includes_committed_wal_transactions_without_modifying_the_original(tmp_path, capsys):
    p = make_db(tmp_path / "live.db", synthetic_rows())
    w, base = writer_with_uncheckpointed_rows(p)
    before = state(tmp_path, "live.db", "live.db-wal")
    code, rep, err = run_json([str(p)], capsys)
    assert code == 0, err
    assert total_rows(rep) == base + 7                                   # the 7 rows that exist ONLY in the WAL are in the result
    assert rep["access"]["mode_used"] == "snapshot" and rep["access"]["committed_wal_included"].startswith("yes") and rep["access"]["wal_bytes_at_open"] > 0
    assert state(tmp_path, "live.db", "live.db-wal") == before          # main file and WAL: byte-for-byte unchanged
    assert {f.name for f in tmp_path.iterdir()} <= {"live.db", "live.db-wal", "live.db-shm"}      # nothing else was created
    w.execute("INSERT INTO observations (source,satellite,acq_datetime_utc,latitude,longitude,first_ingested_at) VALUES ('X','Y','2026-10-28T00:00:00Z',1,1,'2026-10-28T00:00:00Z')")
    w.commit()                                                           # the application can keep writing after the diagnostic ran
    assert w.execute("select count(*) from observations").fetchone()[0] == base + 8
    w.close()


def test_immutable_mode_refuses_when_the_wal_holds_committed_rows_instead_of_reading_a_stale_view(tmp_path, capsys):
    p = make_db(tmp_path / "live.db", synthetic_rows())
    w, base = writer_with_uncheckpointed_rows(p)
    before = state(tmp_path, "live.db", "live.db-wal")
    assert dq.main([str(p), "--mode", "immutable"]) == 2
    err = capsys.readouterr().err
    assert "refusing" in err and "committed" in err and "snapshot" in err
    assert state(tmp_path, "live.db", "live.db-wal") == before
    w.close()


@pytest.mark.parametrize("mode", ["snapshot", "readonly"])
def test_snapshot_and_readonly_modes_both_see_the_wal_and_do_not_touch_the_main_file(tmp_path, capsys, mode):
    p = make_db(tmp_path / "live.db", synthetic_rows())
    w, base = writer_with_uncheckpointed_rows(p)
    before = state(tmp_path, "live.db", "live.db-wal")
    code, rep, err = run_json([str(p), "--mode", mode], capsys)
    assert code == 0, err
    assert total_rows(rep) == base + 7 and rep["access"]["mode_used"] == mode and rep["access"]["committed_wal_included"].startswith("yes")
    assert state(tmp_path, "live.db", "live.db-wal") == before
    w.close()


def test_the_legacy_live_flag_is_the_readonly_mode_and_keeps_the_main_file_identical(tmp_path, capsys):
    p = make_db(tmp_path / "live.db", synthetic_rows())
    before = state(tmp_path, "live.db")
    code, rep, err = run_json([str(p), "--live"], capsys)
    assert code == 0 and rep["access"]["mode_used"] == "readonly" and state(tmp_path, "live.db") == before
    assert {f.name for f in tmp_path.iterdir()} <= {"live.db", "live.db-wal", "live.db-shm"}      # side files SQLite itself may create (documented), nothing else


def test_a_checkpointed_database_is_read_in_immutable_mode_with_no_side_effects_and_an_empty_wal_does_not_block_it(tmp_path, capsys):
    p = make_db(tmp_path / "stable.db", synthetic_rows())
    (tmp_path / "stable.db-wal").write_bytes(b"")                        # an empty -wal file is not committed content
    before = tree_state(tmp_path)
    code, rep, err = run_json([str(p)], capsys)
    assert code == 0 and rep["access"]["mode_used"] == "immutable" and "no -wal content" in rep["access"]["why"]
    assert tree_state(tmp_path) == before


def test_a_non_empty_rollback_journal_is_never_ignored_by_immutable_and_auto_switches_to_the_snapshot(tmp_path, capsys):
    p = make_db(tmp_path / "rb.db", synthetic_rows())
    c = sqlite3.connect(p)
    c.execute("PRAGMA journal_mode=DELETE")
    c.close()
    (tmp_path / "rb.db-journal").write_bytes(b"\x00" * 64)                # not a valid hot journal (SQLite ignores it), but the TOOL must not assume that
    assert dq.main([str(p), "--mode", "immutable"]) == 2
    assert "journal" in capsys.readouterr().err
    code, rep, err = run_json([str(p)], capsys)
    assert code == 0 and rep["access"]["mode_used"] == "snapshot" and total_rows(rep) == len(synthetic_rows())


def test_save_snapshot_writes_a_consistent_self_contained_file_with_the_wal_rows_and_leaves_the_source_untouched(tmp_path, capsys):
    src_dir, out_dir = tmp_path / "src", tmp_path / "out"
    src_dir.mkdir()
    out_dir.mkdir()
    p = make_db(src_dir / "live.db", synthetic_rows())
    w, base = writer_with_uncheckpointed_rows(p)
    before = state(src_dir, "live.db", "live.db-wal")
    dest = out_dir / "snap.db"
    code, rep, err = run_json([str(p), "--save-snapshot", str(dest)], capsys)
    assert code == 0, err
    assert state(src_dir, "live.db", "live.db-wal") == before
    assert sorted(f.name for f in out_dir.iterdir()) == ["snap.db"]       # no .partial, no -wal, no -shm: a single self-contained file
    c = sqlite3.connect(dest)
    assert c.execute("select count(*) from observations").fetchone()[0] == base + 7          # the committed WAL rows are IN the saved snapshot
    assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok" and c.execute("PRAGMA journal_mode").fetchone()[0] == "delete"
    c.close()
    assert rep["access"]["saved_snapshot"] == str(dest) and total_rows(rep) == base + 7
    w.close()


def test_save_snapshot_refuses_to_overwrite_target_the_source_or_its_side_files_or_a_missing_folder(tmp_path, capsys):
    p = make_db(tmp_path / "live.db", synthetic_rows())
    existing = tmp_path / "exists.db"
    existing.write_bytes(b"precious")
    for dest in (existing, p, Path(str(p) + "-wal"), Path(str(p) + "-shm"), tmp_path / "no_such_folder" / "x.db"):
        assert dq.main([str(p), "--save-snapshot", str(dest)]) == 2, dest
        assert "error" in capsys.readouterr().err
    assert existing.read_bytes() == b"precious" and not (tmp_path / "exists.db.partial").exists()


def test_a_failure_while_writing_the_snapshot_leaves_no_partial_and_no_destination(tmp_path, monkeypatch, capsys):
    p = make_db(tmp_path / "live.db", synthetic_rows())
    dest = tmp_path / "snap.db"
    monkeypatch.setattr(dq.os, "replace", lambda *a, **k: (_ for _ in ()).throw(OSError(28, "No space left on device")))
    assert dq.main([str(p), "--save-snapshot", str(dest)]) == 2
    assert "could not write the snapshot" in capsys.readouterr().err
    assert not dest.exists() and not Path(str(dest) + ".partial").exists()


def test_snapshots_taken_while_the_application_keeps_committing_are_always_transactionally_consistent(tmp_path, capsys):
    """A writer thread commits batches of 50 rows. Every snapshot must hold a whole number of batches (never half of one) and pass an integrity check."""
    p = make_db(tmp_path / "busy.db", synthetic_rows())
    base = sqlite3.connect(p).execute("select count(*) from observations").fetchone()[0]
    stop, committed = threading.Event(), []

    def writer():
        w = sqlite3.connect(p, timeout=30)
        w.execute("PRAGMA wal_autocheckpoint=0")
        n = 0
        while not stop.is_set() and n < 400:
            w.executemany("INSERT INTO observations (source,satellite,acq_datetime_utc,latitude,longitude,first_ingested_at) VALUES (?,?,?,?,?,?)",
                          [(N20, "N20", f"2026-11-01T{(n // 60) % 24:02d}:{n % 60:02d}:00Z", 50.0 + n * 0.001, 100.0 + k * 0.001, "2026-11-01T00:00:00Z") for k in range(50)])
            w.commit()
            n += 1
            committed.append(n)
            time.sleep(0.002)
        w.close()

    t = threading.Thread(target=writer)
    t.start()
    counts = []
    try:
        for i in range(6):
            dest = tmp_path / f"snap{i}.db"
            code, rep, err = run_json([str(p), "--mode", "snapshot", "--save-snapshot", str(dest)], capsys)
            assert code == 0, err
            counts.append(total_rows(rep))
            c = sqlite3.connect(dest)
            assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok" and c.execute("select count(*) from observations").fetchone()[0] == total_rows(rep)
            c.close()
            time.sleep(0.01)
    finally:
        stop.set()
        t.join()
    assert all((c - base) % 50 == 0 for c in counts), counts             # never a half-committed batch
    assert counts == sorted(counts) and committed                        # and the snapshots really did observe a moving database


def test_the_documentation_of_the_modes_says_what_each_one_can_and_cannot_see():
    doc = dq.__doc__
    for phrase in ("backup API", "never silently ignores committed WAL content", "REFUSES", "-shm", "--save-snapshot", "immutable", "would silently drop them"):
        assert phrase in doc, phrase
    assert "work on a COPY" not in doc
