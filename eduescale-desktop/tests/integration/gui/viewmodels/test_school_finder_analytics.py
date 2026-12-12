import sqlite3


def test_analytics_selects_offline_or_current_results(
    view_model_components, tmp_path, qtbot
):
    view_model, _, _ = view_model_components
    offline = tmp_path / "offline.sqlite"
    results = tmp_path / "results.sqlite"
    for path, region in ((offline, "Cusco"), (results, "Lima")):
        with sqlite3.connect(path) as connection:
            connection.execute("CREATE TABLE records (region TEXT, payload TEXT)")
            connection.execute("INSERT INTO records VALUES (?, ?)", (region, "{}"))

    view_model._offline_database_path = offline
    view_model._exports.begin_search(tmp_path / "output.xlsx", "")
    view_model._exports.complete_search(results, True)
    model = view_model._analytics
    view_model.startAnalysis("offline")
    qtbot.waitUntil(lambda: not model.running, timeout=10000)
    assert "Cusco: 1" in model.content
    view_model.startAnalysis("results")
    qtbot.waitUntil(lambda: not model.running, timeout=10000)
    assert "Lima: 1" in model.content
    assert "Cusco: 1" not in model.content
    view_model.startAnalysis("unexpected")
    assert "no es válida" in model.error
