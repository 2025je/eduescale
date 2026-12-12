from PySide6.QtCore import QCoreApplication, QSettings

from eduescale.gui.services.preferences import QSettingsDesktopPreferences


def test_preferences_read_defaults_and_legacy_theme(tmp_path):
    application = QCoreApplication.instance() or QCoreApplication([])
    settings = QSettings(
        str(tmp_path / "settings.ini"),
        QSettings.Format.IniFormat,
    )
    settings.setValue("appearance/darkTheme", True)
    preferences = QSettingsDesktopPreferences(settings)

    assert preferences.theme_mode() == "dark"
    assert preferences.data_source() == "online"
    assert preferences.offline_database_path() is None
    assert preferences.window_size() == (1280, 760)
    assert application is not None


def test_preferences_persist_values_and_clamp_window_size(tmp_path):
    application = QCoreApplication.instance() or QCoreApplication([])
    settings = QSettings(
        str(tmp_path / "settings.ini"),
        QSettings.Format.IniFormat,
    )
    preferences = QSettingsDesktopPreferences(settings)
    database_path = tmp_path / "schools.sqlite3"

    assert preferences.save_theme_mode("light")
    assert preferences.save_data_source("offline")
    assert preferences.save_offline_database_selection(database_path)
    assert preferences.save_window_size(400, 500)
    assert preferences.save_last_export_directory(tmp_path)

    assert preferences.theme_mode() == "light"
    assert preferences.data_source() == "offline"
    assert preferences.offline_database_path() == database_path
    assert preferences.window_size() == (560, 600)
    assert preferences.last_export_directory() == tmp_path
    assert application is not None


def test_visible_school_limit_defaults_and_rejects_out_of_range(tmp_path):
    settings = QSettings(
        str(tmp_path / "settings.ini"),
        QSettings.Format.IniFormat,
    )
    preferences = QSettingsDesktopPreferences(settings)

    assert preferences.visible_school_limit() == 10_000
    assert preferences.save_visible_school_limit(25_000)
    assert preferences.visible_school_limit() == 25_000
    settings.setValue("map/visibleSchoolLimit", 5)
    assert preferences.visible_school_limit() == 10_000
    settings.setValue("map/visibleSchoolLimit", "texto")
    assert preferences.visible_school_limit() == 10_000


def test_ui_state_round_trip_and_reject_invalid_values(tmp_path, caplog):
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    preferences = QSettingsDesktopPreferences(settings)

    assert preferences.ui_state("search") == "{}"
    assert preferences.save_ui_state("search", '{"districts":["150101"]}')
    assert (
        QSettingsDesktopPreferences(
            QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
        ).ui_state("search")
        == '{"districts":["150101"]}'
    )
    assert not preferences.save_ui_state("search", "[]")
    assert not preferences.save_ui_state("unexpected", "{}")
    assert not preferences.save_ui_state("export", '{"password":"secret"}')
    assert preferences.save_ui_state("accessibility", '{"textScale":1.5}')
    assert preferences.ui_state("accessibility") == '{"textScale":1.5}'
    assert not preferences.save_ui_state("accessibility", '{"textScale":true}')
    assert not preferences.save_ui_state("accessibility", '{"textScale":2}')
    assert not preferences.save_ui_state("selectionMap", '{"camera":{"zoom":NaN}}')
    assert not preferences.save_ui_state("search", '{"searches":[{"name":"bad"}]}')
    assert preferences.save_ui_state("schoolVisits", '{"statuses":{"123":"visitado"}}')
    assert not preferences.save_ui_state("schoolVisits", '{"statuses":{"1":"x"}}')
    assert preferences.save_ui_state("layerStyles", '{"routes":{"width":4}}')
    assert not preferences.save_ui_state("layerStyles", '{"routes":{"a":[1]}}')
    settings.setValue("uiState/search", "{invalid")
    assert preferences.ui_state("search") == "{}"
    assert "invalid saved UI state" in caplog.text
