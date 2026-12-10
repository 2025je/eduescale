import threading

import pytest

from eduescale.application.errors import SearchCancelled
from eduescale.gui.adapters.offline_map import _ViewportJob
from eduescale.infrastructure.persistence.school_spatial_index import SchoolSpatialIndex


def test_index_groups_offers_and_uses_first_valid_coordinates(tmp_path):
    index = SchoolSpatialIndex(tmp_path / "index.sqlite", create=True)
    school = {"codigo_local": "123", "nombre": "Colegio", "gestion": "publica"}
    try:
        index.add_batch([{**school, "nivel": "primaria", "gestion_dependencia": "A1"}])
        index.add_batch(
            [
                {
                    **school,
                    "nivel": "secundaria",
                    "gestion_dependencia": "A4",
                    "longitud": -77.2,
                    "latitud": -12.1,
                }
            ]
        )
        index.finish()
        details, exceeded = index.visible((-78, -13, -77, -12), 1, lambda: False)
        assert not exceeded
        assert len(details) == 1
        assert details[0]["nivelGlifos"] == "P · S"
        assert details[0]["gestionTipo"] == "mixta"
        assert index.visible((-75, -13, -74, -12), 1, lambda: False) == ([], False)
    finally:
        index.close()


def test_index_enforces_limit_and_handles_wrapped_bounds(tmp_path):
    index = SchoolSpatialIndex(tmp_path / "index.sqlite", create=True)
    try:
        index.add_batch(
            [
                {"codigo_local": str(i), "longitud": longitude, "latitud": 0}
                for i, longitude in enumerate((179.5, -179.5, 0))
            ]
        )
        index.finish()
        assert index.visible((170, -1, 190, 1), 1, lambda: False) == ([], True)
        details, exceeded = index.visible((170, -1, 190, 1), 2, lambda: False)
        assert not exceeded
        assert {item["longitud"] for item in details} == {179.5, -179.5}
        cancelled = threading.Event()
        cancelled.set()
        with pytest.raises(SearchCancelled):
            index.visible((170, -1, 190, 1), 2, cancelled.is_set)
    finally:
        index.close()


def test_offline_map_accepts_exactly_10000_but_rejects_10001(tmp_path, qtbot):
    index_path = tmp_path / "index.sqlite"
    index = SchoolSpatialIndex(index_path, create=True)
    try:
        index.add_batch(
            [
                {
                    "codigo_local": str(i),
                    "longitud": -77 if i < 10_000 else -76.5,
                    "latitud": -12,
                }
                for i in range(10_001)
            ]
        )
        index.finish()
    finally:
        index.close()

    job = _ViewportJob(1, 1, index_path, (-78, -13, -76.9, -11), 10_000)
    with qtbot.waitSignal(job.signals.viewport, timeout=10000) as signal:
        job.execute()
    assert len(signal.args[2]) == 10_000
    assert not signal.args[3]

    job = _ViewportJob(2, 1, index_path, (-78, -13, -76, -11), 10_000)
    with qtbot.waitSignal(job.signals.viewport, timeout=10000) as signal:
        job.execute()
    assert signal.args[2:] == [[], True]
