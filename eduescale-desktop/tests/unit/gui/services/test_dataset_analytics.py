import json
import sqlite3
import threading

import duckdb
import pytest

from eduescale.gui.services.dataset_analytics import (
    AnalysisCancelled,
    AnalyticsSummary,
    analyze_dataset,
)


def create_database(path, rows):
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE records (region TEXT, payload TEXT)")
        connection.executemany("INSERT INTO records VALUES (?, ?)", rows)


def test_aggregates_records_and_missing_fields_from_legacy_database(tmp_path):
    path = tmp_path / "colegios ñ.sqlite"
    create_database(
        path,
        [
            ("Lima", json.dumps({"gestion": "pública", "nivel": "primaria"})),
            ("Lima", json.dumps({"gestion": "pública", "nivel": "secundaria"})),
            ("", json.dumps({"gestion": " ", "nivel": None})),
            ("Cusco", "{}"),
        ],
    )
    result = analyze_dataset(path, threading.Event())
    assert result.total == 4
    assert result.departments == [("Lima", 2), ("Cusco", 1), ("Sin dato", 1)]
    assert result.management == [("Sin dato", 2), ("pública", 2)]
    assert result.levels == [("Sin dato", 2), ("primaria", 1), ("secundaria", 1)]


def test_empty_dataset_and_missing_database(tmp_path):
    path = tmp_path / "empty.sqlite"
    create_database(path, [])
    assert analyze_dataset(path, threading.Event()) == AnalyticsSummary(0, [], [], [])
    missing = tmp_path / "missing.sqlite"
    with pytest.raises(sqlite3.OperationalError):
        analyze_dataset(missing, threading.Event())
    assert not missing.exists()


def test_reports_batch_progress_and_aggregation(tmp_path):
    path = tmp_path / "progress.sqlite"
    create_database(path, [("Lima", "{}")] * 10001)
    progress = []
    summary = analyze_dataset(
        path, threading.Event(), lambda *event: progress.append(event)
    )
    assert summary.total == 10001
    assert progress == [
        (0, 10001, False),
        (5000, 10001, False),
        (10000, 10001, False),
        (10001, 10001, False),
        (10001, 10001, True),
    ]


def test_progress_handles_empty_data_and_cancellation(tmp_path):
    path = tmp_path / "empty.sqlite"
    create_database(path, [])
    progress = []
    analyze_dataset(path, threading.Event(), lambda *event: progress.append(event))
    assert progress == [(0, 0, False), (0, 0, True)]

    create_database_path = tmp_path / "cancel.sqlite"
    create_database(create_database_path, [("Lima", "{}")] * 5001)
    cancelled = threading.Event()
    progress.clear()

    def cancel_after_first_batch(processed, total, aggregating):
        progress.append((processed, total, aggregating))
        if processed:
            cancelled.set()

    with pytest.raises(AnalysisCancelled):
        analyze_dataset(create_database_path, cancelled, cancel_after_first_batch)
    assert progress == [(0, 5001, False), (5000, 5001, False)]


def test_progress_count_and_records_share_a_snapshot(tmp_path):
    path = tmp_path / "snapshot.sqlite"
    create_database(path, [("Lima", "{}")])
    with sqlite3.connect(path) as connection:
        connection.execute("PRAGMA journal_mode=WAL")

    def add_record(processed, total, aggregating):
        if processed == 0 and not aggregating:
            with sqlite3.connect(path) as connection:
                connection.execute("INSERT INTO records VALUES ('Cusco', '{}')")

    summary = analyze_dataset(path, threading.Event(), add_record)
    assert summary.total == 1
    assert summary.departments == [("Lima", 1)]
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM records").fetchone()[0] == 2


def test_invalid_json_and_cancellation_are_reported(tmp_path):
    path = tmp_path / "bad.sqlite"
    create_database(path, [("Lima", "{")])
    with pytest.raises(duckdb.Error):
        analyze_dataset(path, threading.Event())
    cancelled = threading.Event()
    cancelled.set()
    with pytest.raises(AnalysisCancelled):
        analyze_dataset(path, cancelled)
