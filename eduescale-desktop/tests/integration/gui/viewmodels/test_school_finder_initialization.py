import sqlite3
from contextlib import closing
from pathlib import Path
from threading import Event
from typing import cast

import pytest
from eduescale_contracts.schools import SchoolFilters
from PySide6.QtCore import QCoreApplication, QSettings, QUrl

from eduescale.application.use_cases.offline_database import (
    OfflineDatabaseUseCases,
)
from eduescale.gui.adapters.offline_map import OfflineMapRunner
from eduescale.gui.adapters.travel_time import TravelTimes
from eduescale.gui.application import create_view_model
from eduescale.gui.contracts.ports import (
    DataSource,
    DownloadRunnerPort,
    OfflineDatabaseDownloadPort,
)
from eduescale.gui.services.district_map_catalog import DistrictMapCatalog
from eduescale.gui.services.export_history import QSettingsExportHistoryStore
from eduescale.gui.services.export_request_service import ExportRequestService
from eduescale.gui.services.offline_database_update import OfflineDatabaseUpdateService
from eduescale.gui.services.preferences import QSettingsDesktopPreferences
from eduescale.gui.services.saved_search_service import PortableSavedSearchService
from eduescale.gui.services.school_search_service import (
    SchoolSearchRequest,
    SchoolSearchRequestService,
)
from eduescale.gui.services.school_search_workflow import SchoolSearchWorkflow
from eduescale.gui.viewmodels import SchoolFinderViewModel
from eduescale.infrastructure.persistence.local_database import (
    SqliteOfflineDatabaseRepository,
)


def test_create_view_model_accepts_injected_services(
    fake_location_service,
    fake_download_runner,
    fake_export_runner,
    fake_local_database_search_runner,
):
    location_service = fake_location_service
    download_runner = fake_download_runner
    export_runner = fake_export_runner
    local_database_search_runner = fake_local_database_search_runner
    view_model = create_view_model(
        location_service,
        download_runner,
        export_runner,
        local_database_search_runner,
    )

    try:
        assert view_model._location_service is location_service
        assert view_model._school_search_workflow._download_runner is download_runner
        assert view_model._export_runner is export_runner
        assert (
            view_model._school_search_workflow._local_database_search_runner
            is local_database_search_runner
        )
    finally:
        view_model.shutdown()


def test_offline_launch_uses_local_locations_and_preserves_preferences(
    fake_location_service, fake_download_runner, tmp_path, mocker
):
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    preferences = QSettingsDesktopPreferences(settings)
    assert preferences.save_data_source("online")
    assert preferences.save_theme_mode("light")
    load = mocker.spy(fake_location_service, "load")
    basemap_download = mocker.patch("eduescale.gui.adapters.basemap.download_basemap")
    graph_download = mocker.patch("eduescale.gui.adapters.road_graph.download_graph")
    view_model = create_view_model(
        location_service=fake_location_service,
        download_runner=fake_download_runner,
        preferences=preferences,
        offline_mode=True,
        initial_theme="dark",
    )
    errors = []
    view_model.errorRaised.connect(
        lambda title, details: errors.append((title, details))
    )
    try:
        assert view_model.dataSource == "offline"
        assert view_model.themeMode == "dark"
        assert view_model.darkTheme
        assert preferences.data_source() == "online"
        assert preferences.theme_mode() == "light"
        load.assert_not_called()
        view_model.setDataSource("online")
        assert view_model.dataSource == "offline"
        assert not view_model.updateOfflineDatabase("file:///unused.sqlite3")
        assert len(errors) == 2
        assert all("offline" in title.lower() for title, _ in errors)
        assert fake_download_runner.started_requests == []
        assert preferences.data_source() == "online"
        view_model._basemap.download()
        view_model._travel_times._graph.download()
        view_model._updates.check()
        assert "offline" in view_model._basemap.error
        assert "offline" in view_model._travel_times._graph.error
        assert "offline" in view_model._updates.status
        basemap_download.assert_not_called()
        graph_download.assert_not_called()
    finally:
        view_model.shutdown()


def test_initial_database_metadata_does_not_block_and_ignores_stale_results(
    fake_location_service, tmp_path, qtbot, mocker
):
    database_path = tmp_path / "offline.sqlite3"
    database_path.touch()
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    settings.setValue("data/offlineDatabasePath", str(database_path))
    use_cases = mocker.Mock(spec=OfflineDatabaseUseCases)
    started, release = Event(), Event()
    metadata = {
        "unique_records": "1",
        "total_records": "1",
        "pages": "1",
        "updated_at": "2026-01-01T00:00:00Z",
    }

    def read_metadata(path):
        started.set()
        assert release.wait(10)
        return metadata

    use_cases.read_metadata.side_effect = read_metadata
    view_model = create_view_model(
        location_service=fake_location_service,
        preferences=QSettingsDesktopPreferences(settings),
        offline_database_use_cases=use_cases,
    )
    try:
        assert not started.is_set()
        assert "Leyendo estadísticas" in view_model.offlineDatabaseStats
        qtbot.waitUntil(started.is_set, timeout=5000)
        newer = dict(metadata, unique_records="2", total_records="2")
        view_model._database_published(database_path, newer)
        release.set()
        qtbot.waitUntil(
            lambda: view_model._initial_database_metadata_worker is None, timeout=5000
        )
        assert "2 colegios" in view_model.offlineDatabaseStats
    finally:
        release.set()
        view_model.shutdown()


def test_initial_database_metadata_failure_is_visible(
    fake_location_service, tmp_path, qtbot, mocker
):
    database_path = tmp_path / "offline.sqlite3"
    database_path.touch()
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    settings.setValue("data/offlineDatabasePath", str(database_path))
    use_cases = mocker.Mock(spec=OfflineDatabaseUseCases)
    use_cases.read_metadata.side_effect = ValueError("Base dañada")
    view_model = create_view_model(
        location_service=fake_location_service,
        preferences=QSettingsDesktopPreferences(settings),
        offline_database_use_cases=use_cases,
    )
    try:
        qtbot.waitUntil(
            lambda: "No se pudieron leer" in view_model.offlineDatabaseStats,
            timeout=5000,
        )
    finally:
        view_model.shutdown()


def test_initial_database_metadata_updates_stats(
    fake_location_service, tmp_path, qtbot, mocker
):
    database_path = tmp_path / "offline.sqlite3"
    database_path.touch()
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    settings.setValue("data/offlineDatabasePath", str(database_path))
    use_cases = mocker.Mock(spec=OfflineDatabaseUseCases)
    use_cases.read_metadata.return_value = {
        "unique_records": "1",
        "total_records": "1",
        "pages": "1",
        "updated_at": "2026-01-01T00:00:00Z",
    }
    view_model = create_view_model(
        location_service=fake_location_service,
        preferences=QSettingsDesktopPreferences(settings),
        offline_database_use_cases=use_cases,
    )
    try:
        qtbot.waitUntil(lambda: "1 colegio" in view_model.offlineDatabaseStats)
        use_cases.read_metadata.assert_called_once_with(database_path)
    finally:
        view_model.shutdown()


def test_initial_database_metadata_uses_real_offline_repository(
    fake_location_service, tmp_path, qtbot
):
    database_path = tmp_path / "offline.sqlite3"
    with closing(sqlite3.connect(database_path)) as database:
        database.execute(
            "CREATE TABLE records(region TEXT, province TEXT, district TEXT, payload TEXT)"
        )
        database.execute("INSERT INTO records VALUES ('Lima', 'Lima', 'Lima', '{}')")
        database.execute("CREATE TABLE metadata(key TEXT, value TEXT)")
        database.executemany(
            "INSERT INTO metadata VALUES (?, ?)",
            [
                ("unique_records", "1"),
                ("total_records", "1"),
                ("pages", "1"),
                ("updated_at", "2026-01-01T00:00:00Z"),
            ],
        )
        database.commit()
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    settings.setValue("data/offlineDatabasePath", str(database_path))
    view_model = create_view_model(
        location_service=fake_location_service,
        preferences=QSettingsDesktopPreferences(settings),
    )
    try:
        qtbot.waitUntil(lambda: "1 colegio" in view_model.offlineDatabaseStats)
    finally:
        view_model.shutdown()


def test_fake_download_runner_satisfies_split_runner_ports(fake_download_runner):
    download_runner = fake_download_runner

    assert isinstance(download_runner, DownloadRunnerPort)
    assert isinstance(download_runner, OfflineDatabaseDownloadPort)


def test_search_workflow_rejects_overlapping_operations_without_replacing_active_one(
    fake_download_runner,
    fake_local_database_search_runner,
):
    download_runner = fake_download_runner
    local_database_search_runner = fake_local_database_search_runner
    workflow = SchoolSearchWorkflow(download_runner, local_database_search_runner)
    request = SchoolSearchRequest(
        output_path=Path("schools.xlsx"),
        filter_sets=[SchoolFilters(management=["publica"], level=["primaria"])],
        offline_database_path=None,
        local_filters=None,
        summary="",
    )

    with pytest.raises(ValueError, match="Unknown school data source"):
        workflow.start_search(request, cast(DataSource, "unknown"))

    workflow.start_search(request, "online")

    with pytest.raises(RuntimeError, match="another operation is active"):
        workflow.start_database_update(Path("database.sqlite3"))

    with pytest.raises(RuntimeError, match="another operation is active"):
        workflow.start_search(request, "offline")

    workflow.cancel()

    assert len(download_runner.started_requests) == 1
    assert download_runner.cancel_requests == 1
    assert local_database_search_runner.started_requests == []
    assert local_database_search_runner.cancel_requests == 0
    workflow.shutdown()


def test_restores_export_folder_and_window_size(
    fake_location_service,
    fake_download_runner,
    fake_export_runner,
    fake_local_database_search_runner,
    tmp_path,
):
    application = QCoreApplication.instance() or QCoreApplication([])
    settings = QSettings(
        str(tmp_path / "settings.ini"),
        QSettings.Format.IniFormat,
    )
    settings.setValue("export/lastDirectory", str(tmp_path))
    settings.setValue("window/width", 400)
    settings.setValue("window/height", "invalid")
    district_map_catalog = DistrictMapCatalog()
    offline_database_use_cases = OfflineDatabaseUseCases(
        SqliteOfflineDatabaseRepository()
    )
    download_runner = fake_download_runner
    view_model = SchoolFinderViewModel(
        location_service=fake_location_service,
        school_search_workflow=SchoolSearchWorkflow(
            download_runner,
            fake_local_database_search_runner,
        ),
        preferences=QSettingsDesktopPreferences(settings),
        export_runner=fake_export_runner,
        offline_database_update_service=OfflineDatabaseUpdateService(
            offline_database_use_cases,
            download_runner,
        ),
        export_history_store=QSettingsExportHistoryStore(settings),
        district_map_catalog=district_map_catalog,
        saved_search_service=PortableSavedSearchService(district_map_catalog),
        school_search_service=SchoolSearchRequestService(
            district_map_catalog,
            offline_database_use_cases,
        ),
        export_request_service=ExportRequestService(),
        offline_database_use_cases=offline_database_use_cases,
        offline_map_runner=OfflineMapRunner(offline_database_use_cases),
        data_directory=tmp_path,
        travel_times=TravelTimes(tmp_path),
    )

    try:
        assert Path(QUrl(view_model.defaultOutputUrl).toLocalFile()) == (
            tmp_path / "colegios_escale.xlsx"
        )
        assert view_model.windowWidth == 560
        assert view_model.windowHeight == 760

        view_model.saveWindowSize(900, 700)

        assert settings.value("window/width", type=int) == 900
        assert settings.value("window/height", type=int) == 700

        view_model.startSearch(
            QUrl.fromLocalFile(str(tmp_path / "export.xlsx")).toString(),
            [{"management": "publica", "level": "primaria"}],
        )

        assert settings.value("export/lastDirectory") == str(tmp_path)
        assert application is not None
    finally:
        view_model.shutdown()


def test_restores_legacy_theme_and_persists_theme_mode(
    fake_location_service,
    fake_download_runner,
    fake_export_runner,
    fake_local_database_search_runner,
    tmp_path,
    qtbot,
):
    application = QCoreApplication.instance() or QCoreApplication([])
    settings = QSettings(
        str(tmp_path / "settings.ini"),
        QSettings.Format.IniFormat,
    )
    settings.setValue("appearance/darkTheme", True)
    district_map_catalog = DistrictMapCatalog()
    offline_database_use_cases = OfflineDatabaseUseCases(
        SqliteOfflineDatabaseRepository()
    )
    download_runner = fake_download_runner
    view_model = SchoolFinderViewModel(
        location_service=fake_location_service,
        school_search_workflow=SchoolSearchWorkflow(
            download_runner,
            fake_local_database_search_runner,
        ),
        preferences=QSettingsDesktopPreferences(settings),
        export_runner=fake_export_runner,
        offline_database_update_service=OfflineDatabaseUpdateService(
            offline_database_use_cases,
            download_runner,
        ),
        export_history_store=QSettingsExportHistoryStore(settings),
        district_map_catalog=district_map_catalog,
        saved_search_service=PortableSavedSearchService(district_map_catalog),
        school_search_service=SchoolSearchRequestService(
            district_map_catalog,
            offline_database_use_cases,
        ),
        export_request_service=ExportRequestService(),
        offline_database_use_cases=offline_database_use_cases,
        offline_map_runner=OfflineMapRunner(offline_database_use_cases),
        data_directory=tmp_path,
        travel_times=TravelTimes(tmp_path),
    )
    changes = []
    view_model.darkThemeChanged.connect(lambda: changes.append(view_model.darkTheme))

    try:
        assert view_model.darkTheme is True
        assert view_model.themeMode == "dark"

        with qtbot.waitSignal(view_model.darkThemeChanged, timeout=5000):
            view_model.setThemeMode("light")

        assert view_model.darkTheme is False
        assert view_model.themeMode == "light"
        assert settings.value("appearance/themeMode") == "light"
        assert changes == [False]
        assert application is not None
    finally:
        view_model.shutdown()


def test_visible_school_limit_is_clamped_applied_and_persisted(
    view_model_components, qtbot
):
    view_model, _, errors = view_model_components
    runner = view_model._offline_map_runner
    assert view_model.visibleSchoolLimit == 10_000
    assert "10 000" in view_model.schoolLimitMessage

    with qtbot.waitSignal(view_model.visibleSchoolLimitChanged, timeout=1000):
        view_model.setVisibleSchoolLimit(20_000)
    assert runner._limit == 20_000
    assert view_model._preferences.visible_school_limit() == 20_000
    assert "20 000" in view_model.schoolLimitMessage

    view_model.setVisibleSchoolLimit(10**9)
    assert view_model.visibleSchoolLimit == view_model.maxVisibleSchoolLimit
    view_model.setVisibleSchoolLimit(1)
    assert view_model.visibleSchoolLimit == view_model.minVisibleSchoolLimit
    assert errors == []


def test_location_facade_ignores_stale_responses_and_reloads_for_offline(
    view_model_components, mocker, qtbot
):
    view_model, _, _ = view_model_components
    service = view_model._location_service
    load = mocker.patch.object(service, "load")
    changes = []
    view_model.provincesChanged.connect(
        lambda: changes.append(list(view_model.provinces))
    )

    view_model.selectRegion("15")
    view_model.selectRegion("13")
    with qtbot.assertNotEmitted(view_model.provincesChanged):
        service.loaded.emit("provinces", "15", [("1501", "Lima")])
    assert view_model.provinces == [{"label": "Cargando provincias...", "code": ""}]
    with qtbot.waitSignal(view_model.provincesChanged, timeout=5000):
        service.loaded.emit("provinces", "13", [("1301", "Trujillo")])
    assert view_model.provinces[-1] == {"label": "Trujillo", "code": "1301"}
    assert changes[-1] == view_model.provinces
    assert view_model.statusText == "Ubicaciones cargadas desde ESCALE."

    view_model.selectProvince("1301")
    view_model.setDataSource("offline")
    assert view_model.provinces[-1]["code"].startswith("13")
    assert any(item["code"] == "130101" for item in view_model.districts)
    local_districts = list(view_model.districts)
    service.loaded.emit("districts", "1301", [("130199", "Obsoleto")])
    assert view_model.districts == local_districts
    view_model.setDataSource("online")
    assert load.call_args_list[-3:] == [
        mocker.call("regions", ""),
        mocker.call("provinces", "13"),
        mocker.call("districts", "1301"),
    ]
    service.failed.emit("districts", "1501", "respuesta antigua")
    assert view_model.districts == local_districts
    service.failed.emit("districts", "1301", "sin conexión")
    assert view_model.districts == [{"label": "No se pudo cargar", "code": ""}]
    assert view_model.statusText.endswith("sin conexión")


def test_appearance_facade_forwards_errors_and_changes(
    view_model_components, mocker, qtbot
):
    view_model, _, errors = view_model_components
    theme_changes = []
    view_model.themeModeChanged.connect(
        lambda: theme_changes.append(view_model.themeMode)
    )
    mocker.patch.object(view_model._preferences, "save_theme_mode", return_value=False)

    with qtbot.assertNotEmitted(view_model.themeModeChanged):
        view_model.setThemeMode("invalid")
    assert errors[-1][0] == "Tema no válido"
    assert theme_changes == []

    with qtbot.waitSignal(view_model.themeModeChanged, timeout=5000):
        view_model.setThemeMode("dark")
    assert view_model.themeMode == "dark"
    assert view_model.darkTheme is True
    assert theme_changes == ["dark"]
    assert errors[-1][0] == "No se pudo guardar el tema"


def test_system_appearance_changes_only_apply_in_system_mode(
    view_model_components, mocker, qtbot
):
    view_model, _, _ = view_model_components
    appearance = view_model._appearance
    system_dark = mocker.patch.object(
        appearance, "_system_prefers_dark_theme", return_value=True
    )
    changes = []
    view_model.darkThemeChanged.connect(lambda: changes.append(view_model.darkTheme))
    view_model.setThemeMode("light")
    changes.clear()
    with qtbot.assertNotEmitted(view_model.darkThemeChanged):
        appearance._system_color_scheme_changed()
    assert view_model.darkTheme is False
    assert changes == []

    with qtbot.waitSignal(view_model.darkThemeChanged, timeout=5000):
        view_model.setThemeMode("system")
    assert view_model.darkTheme is True
    system_dark.return_value = False
    with qtbot.waitSignal(view_model.darkThemeChanged, timeout=5000):
        appearance._system_color_scheme_changed()
    assert view_model.darkTheme is False
    assert changes == [True, False]


def test_system_high_contrast_changes_in_all_theme_modes(
    view_model_components, mocker, qtbot
):
    view_model, _, _ = view_model_components
    appearance = view_model._appearance
    system_contrast = mocker.patch.object(
        appearance, "_system_prefers_high_contrast", return_value=True
    )
    view_model.setThemeMode("light")
    with qtbot.waitSignal(view_model.highContrastChanged, timeout=5000):
        appearance._system_contrast_changed()
    assert view_model.highContrast is True
    with qtbot.assertNotEmitted(view_model.highContrastChanged):
        appearance._system_contrast_changed()
    system_contrast.return_value = False
    with qtbot.waitSignal(view_model.highContrastChanged, timeout=5000):
        appearance._system_contrast_changed()
    assert view_model.highContrast is False
