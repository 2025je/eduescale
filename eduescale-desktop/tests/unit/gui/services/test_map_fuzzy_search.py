import json
import threading

from eduescale.gui.services import map_fuzzy_search
from eduescale.gui.services.map_fuzzy_search import MapFuzzySearch, search_candidates


def test_fuzzy_search_matches_typos_and_accents():
    candidates = [
        {
            "level": "district",
            "code": "1",
            "label": "Miraflores",
            "subtitle": "Distrito",
        },
        {"level": "school", "code": "2", "label": "José María", "subtitle": "Colegio"},
        {"level": "district", "code": "3", "label": "Cusco", "subtitle": "Distrito"},
    ]
    assert search_candidates("miraflres", candidates)[0]["code"] == "1"
    assert search_candidates("jose maria", candidates)[0]["code"] == "2"
    assert search_candidates("xy", candidates) == []
    assert search_candidates("zzzzzzzzzz", candidates) == []


def test_fuzzy_search_worker_reports_results_and_bad_input(qtbot):
    service = MapFuzzySearch()
    try:
        with qtbot.waitSignal(service.completed, timeout=5000) as signal:
            service.search(
                "map:1",
                "miraflres",
                json.dumps(
                    [
                        {
                            "level": "district",
                            "code": "1",
                            "label": "Miraflores",
                            "subtitle": "Distrito",
                        }
                    ]
                ),
            )
        assert signal.args[:2] == ["map:1", "miraflres"]
        assert json.loads(signal.args[2])[0]["code"] == "1"
        with qtbot.waitSignal(service.failed, timeout=5000):
            service.search("map:2", "test", "{}")
    finally:
        service.shutdown()


def test_fuzzy_school_index_tracks_each_map_and_removals(qtbot):
    service = MapFuzzySearch()

    def search(owner):
        with qtbot.waitSignal(service.completed, timeout=5000) as signal:
            service.search(owner + ":1", "colegio ejemlo", "[]")
        return json.loads(signal.args[2])

    try:
        service.updateSchools(
            "map",
            json.dumps(
                [
                    {
                        "schoolId": "school-1",
                        "nombre": "Colegio Ejemplo",
                        "longitud": -77.2,
                        "latitud": -12.1,
                    }
                ]
            ),
        )
        assert search("map")[0]["code"] == "school-1"
        assert search("other") == []
        service.removeSchools("map", '["school-1"]')
        assert search("map") == []
        service.updateSchools(
            "map",
            '[{"schoolId":"school-1","nombre":"Colegio Ejemplo","longitud":-77,"latitud":-12}]',
        )
        service.clearSchools("map")
        assert search("map") == []
    finally:
        service.shutdown()


def test_fuzzy_search_skips_obsolete_queued_queries(qtbot, monkeypatch):
    entered = threading.Event()
    release = threading.Event()
    calls = []

    def search(query, candidates):
        calls.append(query)
        if query == "first":
            entered.set()
            assert release.wait(5)
        return []

    monkeypatch.setattr(map_fuzzy_search, "search_candidates", search)
    service = MapFuzzySearch()
    try:
        service.search("map:1", "first", "[]")
        qtbot.waitUntil(entered.is_set, timeout=5000)
        service.search("map:2", "second", "[]")
        with qtbot.waitSignal(service.completed, timeout=5000) as signal:
            service.search("map:3", "third", "[]")
            release.set()
        assert signal.args[:2] == ["map:3", "third"]
        assert calls == ["first", "third"]
    finally:
        release.set()
        service.shutdown()
