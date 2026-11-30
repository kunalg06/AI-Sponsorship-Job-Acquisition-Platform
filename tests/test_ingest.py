import sqlite3
import threading
import time

import pytest

from register import ingest as ingest_module
from register.db import (
    BUSY_TIMEOUT_MS,
    INSERT_BATCH_ROWS,
    SponsorRecord,
    connect,
    count,
    get_current_source_updated,
    is_noop_refresh,
    lookup,
    lookup_contains,
    replace_all,
)
from register.normalize import make_match_key

SAMPLE_CSV = (
    "Organisation Name,Town/City,County,Type & Rating,Route\n"
    " BOLTWHIZ LIMITED,Dunfermline,Scotland,Worker (A rating),Skilled Worker\n"
    " HAH Hospitality Limited t/a Indian Affair Ancoats,Manchester,,Worker (A rating),Skilled Worker\n"
    " COST CUTTER RUGBY LIMITED    ,RUGBY,WARWICKSHIRE ,Worker (A rating),Skilled Worker\n"
    " F-Secure (UK) Limited,Gerrards Cross,Buckinghamshire,Worker (A rating),Skilled Worker\n"
)


def test_guess_source_updated_from_filename():
    source = (
        "https://assets.publishing.service.gov.uk/media/x/"
        "SP_-_Worker_and_Temporary_Worker_Web_Register_-_2026-07-03.csv"
    )
    assert ingest_module.guess_source_updated(source) == "2026-07-03"


def test_guess_source_updated_returns_none_when_absent():
    assert ingest_module.guess_source_updated("https://example.com/register.csv") is None


def test_parse_rows_trims_every_field():
    rows = ingest_module.parse_rows(SAMPLE_CSV)
    assert rows[2]["Organisation Name"] == "COST CUTTER RUGBY LIMITED"
    assert rows[2]["County"] == "WARWICKSHIRE"


def test_parse_rows_rejects_missing_columns():
    with pytest.raises(ValueError, match="missing expected columns"):
        ingest_module.parse_rows("Organisation Name,Route\nFoo,Skilled Worker\n")


def test_build_records_normalizes_names():
    rows = ingest_module.parse_rows(SAMPLE_CSV)
    records = ingest_module.build_records(rows, source_updated="2026-07-03")
    by_match_key = {r.match_key: r for r in records}

    assert "HAH HOSPITALITY" in by_match_key
    assert by_match_key["HAH HOSPITALITY"].trading_name == "Indian Affair Ancoats"
    assert "COST CUTTER RUGBY" in by_match_key
    assert by_match_key["F-SECURE UK"].town_city == "Gerrards Cross"
    assert all(r.source_updated == "2026-07-03" for r in records)


def test_full_ingest_pipeline_from_local_csv_then_lookup(tmp_path):
    csv_path = tmp_path / "register.csv"
    csv_path.write_text(SAMPLE_CSV, encoding="utf-8")
    db_path = tmp_path / "sponsors.db"

    summary = ingest_module.ingest(str(csv_path), str(db_path))

    assert summary["rows_loaded"] == 4
    assert summary["rows_in_db"] == 4

    conn = connect(db_path)
    try:
        # A job posting might spell the company differently in case/whitespace
        # and without the legal suffix - the lookup still has to find it.
        rows = lookup(conn, make_match_key("Cost Cutter Rugby"))
        assert len(rows) == 1
        assert rows[0]["organisation_name"] == "COST CUTTER RUGBY LIMITED"

        rows = lookup(conn, make_match_key("Some Company Nobody Sponsors"))
        assert rows == []
    finally:
        conn.close()


def test_lookup_contains_finds_brand_name_inside_full_legal_entity(tmp_path):
    csv_path = tmp_path / "register.csv"
    csv_path.write_text(
        "Organisation Name,Town/City,County,Type & Rating,Route\n"
        " Bending Spoons Operations S.P.A.(UK Branch),London,,Worker (A rating),Skilled Worker\n",
        encoding="utf-8",
    )
    db_path = tmp_path / "sponsors.db"
    ingest_module.ingest(str(csv_path), str(db_path))

    conn = connect(db_path)
    try:
        # Exact lookup fails - the register has the full legal entity name.
        assert lookup(conn, make_match_key("Bending Spoons")) == []

        rows = lookup_contains(conn, make_match_key("Bending Spoons"))
        assert len(rows) == 1
        assert "Bending Spoons Operations" in rows[0]["organisation_name"]
    finally:
        conn.close()


def test_lookup_contains_escapes_sql_wildcard_characters(tmp_path):
    csv_path = tmp_path / "register.csv"
    csv_path.write_text(
        "Organisation Name,Town/City,County,Type & Rating,Route\n"
        " Some Normal Company Ltd,London,,Worker (A rating),Skilled Worker\n",
        encoding="utf-8",
    )
    db_path = tmp_path / "sponsors.db"
    ingest_module.ingest(str(csv_path), str(db_path))

    conn = connect(db_path)
    try:
        # A literal "%" or "_" in the query must not act as a SQL wildcard.
        assert lookup_contains(conn, "100%_MATCH") == []
    finally:
        conn.close()


def test_reingest_replaces_rather_than_appends(tmp_path):
    csv_path = tmp_path / "register.csv"
    db_path = tmp_path / "sponsors.db"

    csv_path.write_text(SAMPLE_CSV, encoding="utf-8")
    ingest_module.ingest(str(csv_path), str(db_path))

    # Simulate a refreshed register with fewer rows.
    csv_path.write_text(SAMPLE_CSV.splitlines()[0] + "\n" + SAMPLE_CSV.splitlines()[1] + "\n", encoding="utf-8")
    summary = ingest_module.ingest(str(csv_path), str(db_path))

    assert summary["rows_loaded"] == 1
    assert summary["rows_in_db"] == 1


def test_connect_sets_busy_timeout_pragma(tmp_path):
    db_path = tmp_path / "sponsors.db"
    conn = connect(db_path)
    try:
        # PRAGMA busy_timeout with no argument returns the current value (ms).
        assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == BUSY_TIMEOUT_MS
    finally:
        conn.close()


def test_busy_timeout_lets_a_concurrent_writer_wait_out_a_held_lock(tmp_path):
    # Exercises what busy_timeout is actually for - a duration proxy alone
    # (see test_replace_all_completes_well_within_busy_timeout below) never
    # touches real lock contention. conn1 holds the write lock; a second
    # connection's write must wait for it to release, not immediately raise
    # "database is locked".
    db_path = tmp_path / "sponsors.db"
    conn1 = connect(db_path)
    conn1.execute("BEGIN IMMEDIATE")
    conn1.execute(
        "INSERT INTO sponsors (organisation_name, match_key, route) VALUES (?, ?, ?)",
        ("Holder Ltd", "holderltd", "Skilled Worker"),
    )

    result: dict = {}
    waiter_started = threading.Event()

    def waiting_writer():
        # Its own connection, opened and used entirely on this thread -
        # sqlite3 connections aren't safe to share across threads.
        conn2 = connect(db_path)
        start = time.perf_counter()
        waiter_started.set()  # the hold below is timed from here, not from thread creation
        try:
            conn2.execute(
                "INSERT INTO sponsors (organisation_name, match_key, route) VALUES (?, ?, ?)",
                ("Waiter Ltd", "waiterltd", "Skilled Worker"),
            )
            conn2.commit()
            result["elapsed"] = time.perf_counter() - start
            result["error"] = None
        except sqlite3.OperationalError as exc:
            result["error"] = exc
        finally:
            conn2.close()

    waiter = threading.Thread(target=waiting_writer)
    waiter.start()
    assert waiter_started.wait(timeout=5)

    hold_seconds = 0.5
    time.sleep(hold_seconds)
    conn1.commit()
    conn1.close()
    waiter.join(timeout=BUSY_TIMEOUT_MS / 1000)

    assert result.get("error") is None
    # Proves the writer actually waited for the lock rather than getting
    # lucky - it couldn't have completed before conn1 released it.
    assert result["elapsed"] >= hold_seconds


def test_replace_all_completes_well_within_busy_timeout(tmp_path):
    # register/db.py's busy_timeout is sized against replace_all()'s
    # real-world cost - this guards that assumption against a future
    # regression (e.g. a schema change adding an expensive trigger/index)
    # eroding the safety margin without anyone noticing. A mix of NULL
    # optional fields and varying name lengths, not uniform rows, since a
    # regression tied to data shape (not just row count) should show up too.
    records = [
        SponsorRecord(
            organisation_name=f"Company {i} International Holdings Ltd" if i % 5 == 0 else f"Company {i} Ltd",
            trading_name=f"Co{i}" if i % 3 == 0 else None,
            match_key=f"company{i}ltd",
            town_city="London" if i % 2 == 0 else None,
            county="Greater London" if i % 2 == 0 else None,
            rating="A rating",
            route="Skilled Worker",
            source_updated="2026-07-01",
        )
        for i in range(100_000)
    ]

    conn = connect(tmp_path / "sponsors.db")
    try:
        start = time.perf_counter()
        loaded = replace_all(conn, records)
        elapsed_ms = (time.perf_counter() - start) * 1000
        row_count = count(conn)
    finally:
        conn.close()

    assert loaded == 100_000
    assert row_count == 100_000  # loaded is just len(records) - this confirms it actually persisted
    # Order-of-magnitude margin, not a hair's-breadth pass: a one-off manual
    # measurement against the real 142k-row register found its worst of 3
    # trials at 635ms, well under a third of BUSY_TIMEOUT_MS.
    assert elapsed_ms < BUSY_TIMEOUT_MS / 3


def test_get_current_source_updated_returns_none_for_empty_table(tmp_path):
    db_path = tmp_path / "sponsors.db"
    conn = connect(db_path)
    try:
        assert get_current_source_updated(conn) is None
    finally:
        conn.close()


def test_get_current_source_updated_returns_value_after_ingest(tmp_path):
    csv_path = tmp_path / "register-2026-07-03.csv"
    csv_path.write_text(SAMPLE_CSV, encoding="utf-8")
    db_path = tmp_path / "sponsors.db"

    ingest_module.ingest(str(csv_path), str(db_path))

    conn = connect(db_path)
    try:
        assert get_current_source_updated(conn) == "2026-07-03"
    finally:
        conn.close()


def test_is_noop_refresh_true_when_dates_match():
    assert is_noop_refresh("2026-07-03", "2026-07-03") is True


def test_is_noop_refresh_false_when_dates_differ():
    assert is_noop_refresh("2026-06-01", "2026-07-03") is False


def test_is_noop_refresh_false_when_previous_is_none():
    assert is_noop_refresh(None, "2026-07-03") is False


def test_is_noop_refresh_false_when_both_unparseable():
    # None (fresh ingest()) and "" (a DB round-trip of the same unparseable
    # case) must not be treated as a match just because they're both falsy.
    assert is_noop_refresh(None, None) is False
    assert is_noop_refresh("", "") is False
    assert is_noop_refresh("", None) is False


def test_replace_all_loads_every_row_across_batch_boundaries(tmp_path):
    """replace_all() batches rows into multi-row INSERTs (see INSERT_BATCH_ROWS),
    so the row count must survive a load that is not a whole number of batches -
    off-by-one slicing here would silently drop or duplicate real sponsors."""
    total = INSERT_BATCH_ROWS * 2 + 7
    records = [
        SponsorRecord(
            organisation_name=f"Company {i} Ltd",
            trading_name=None,
            match_key=f"company{i}ltd",
            town_city="London",
            county="Greater London",
            rating="Worker (A rating)",
            route="Skilled Worker",
            source_updated="2026-07-03",
        )
        for i in range(total)
    ]
    conn = connect(tmp_path / "sponsors.db")
    try:
        assert replace_all(conn, records) == total
        assert count(conn) == total
        # Spot-check a row from the first, middle, and final partial batch.
        for i in (0, INSERT_BATCH_ROWS, total - 1):
            rows = lookup(conn, f"company{i}ltd")
            assert len(rows) == 1
            assert rows[0]["organisation_name"] == f"Company {i} Ltd"
            assert rows[0]["town_city"] == "London"
    finally:
        conn.close()


def test_replace_all_stays_under_the_sqlite_bound_parameter_limit():
    """A batch is INSERT_BATCH_ROWS x 8 bound parameters in one statement.
    SQLite's SQLITE_MAX_VARIABLE_NUMBER is 32766 on modern builds; exceeding it
    raises OperationalError at ingest time, so the batch size is capped by that
    limit rather than free to be tuned upward for throughput."""
    assert INSERT_BATCH_ROWS * 8 <= 32766


# --------------------------------------------------------------------------- download and import record (SPEC FR-01)

URL = "https://assets.publishing.service.gov.uk/media/2026-11-27_-_Worker_and_Temporary_Worker.csv"


class _FakeResponse:
    def __init__(self, data: bytes):
        self._data = data

    def read(self):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _serve(monkeypatch, data: bytes, seen: list | None = None):
    def fake_urlopen(url, timeout=None):
        if seen is not None:
            seen.append((url, timeout))
        return _FakeResponse(data)
    monkeypatch.setattr(ingest_module.urllib.request, "urlopen", fake_urlopen)


def test_ingest_downloads_a_url_and_records_where_when_and_which_file(tmp_path, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from register.db import get_last_import

    seen: list = []
    _serve(monkeypatch, SAMPLE_CSV.encode("utf-8-sig"), seen)  # the real file starts with a byte-order mark
    db_path = tmp_path / "sponsors.db"
    before = datetime.now(timezone.utc)

    summary = ingest_module.ingest(URL, str(db_path))

    assert seen == [(URL, 60)]  # fetched once, with a timeout
    assert summary["rows_loaded"] == 4 and summary["source_updated"] == "2026-11-27"
    conn = connect(db_path)
    try:
        record = get_last_import(conn)
        assert record["source"] == URL and record["source_updated"] == "2026-11-27" and record["rows_loaded"] == 4
        assert len(record["file_sha256"]) == 64
        at = datetime.fromisoformat(record["imported_at"])
        assert at.utcoffset() == timedelta(0) and before - timedelta(seconds=2) <= at <= datetime.now(timezone.utc) + timedelta(seconds=2)
    finally:
        conn.close()


def test_the_file_fingerprint_changes_only_when_the_file_changes(tmp_path, monkeypatch):
    from register.db import get_last_import

    db_path = tmp_path / "sponsors.db"
    hashes = []
    for csv_text in (SAMPLE_CSV, SAMPLE_CSV, SAMPLE_CSV + " NEW CO LIMITED,Leeds,,Worker (A rating),Skilled Worker\n"):
        _serve(monkeypatch, csv_text.encode("utf-8"))
        ingest_module.ingest(URL, str(db_path))
        conn = connect(db_path)
        try:
            hashes.append(get_last_import(conn)["file_sha256"])
        finally:
            conn.close()
    assert hashes[0] == hashes[1] != hashes[2]


def test_a_failed_download_leaves_the_existing_register_untouched(tmp_path, monkeypatch):
    import urllib.error
    from register.db import get_last_import

    db_path = tmp_path / "sponsors.db"
    csv_path = tmp_path / "register.csv"
    csv_path.write_text(SAMPLE_CSV, encoding="utf-8")
    ingest_module.ingest(str(csv_path), str(db_path))

    def broken(url, timeout=None):
        raise urllib.error.URLError("network down")
    monkeypatch.setattr(ingest_module.urllib.request, "urlopen", broken)
    with pytest.raises(urllib.error.URLError):
        ingest_module.ingest(URL, str(db_path))

    conn = connect(db_path)
    try:
        assert count(conn) == 4 and get_last_import(conn)["source"] == str(csv_path)  # nothing wiped, no new record
    finally:
        conn.close()


def test_a_download_that_is_not_a_register_is_refused_and_changes_nothing(tmp_path, monkeypatch):
    from register.db import get_last_import

    db_path = tmp_path / "sponsors.db"
    csv_path = tmp_path / "register.csv"
    csv_path.write_text(SAMPLE_CSV, encoding="utf-8")
    ingest_module.ingest(str(csv_path), str(db_path))

    _serve(monkeypatch, b"<html><body>Service unavailable</body></html>")
    with pytest.raises(ValueError, match="missing expected columns"):
        ingest_module.ingest(URL, str(db_path))

    conn = connect(db_path)
    try:
        assert count(conn) == 4 and get_last_import(conn)["source"] == str(csv_path)
    finally:
        conn.close()


def test_a_database_created_before_import_records_gains_the_table_without_losing_data(tmp_path):
    import sqlite3
    from register.db import get_last_import

    db_path = tmp_path / "old.db"
    old = sqlite3.connect(db_path)
    old.execute("CREATE TABLE sponsors (id INTEGER PRIMARY KEY, organisation_name TEXT NOT NULL, trading_name TEXT, match_key TEXT NOT NULL, town_city TEXT, county TEXT, rating TEXT, route TEXT NOT NULL, source_updated TEXT)")
    old.execute("INSERT INTO sponsors (organisation_name, match_key, route) VALUES ('OLD LTD', 'old', 'Skilled Worker')")
    old.commit()
    old.close()

    conn = connect(db_path)
    try:
        assert count(conn) == 1 and get_last_import(conn) is None  # existing rows kept, no import recorded yet
    finally:
        conn.close()
