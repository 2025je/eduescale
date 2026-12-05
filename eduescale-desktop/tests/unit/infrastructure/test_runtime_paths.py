from eduescale.infrastructure.runtime import paths


def test_legacy_directory_prefers_localappdata_then_xdg(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "xdg"))
    assert paths.legacy_data_directory() == tmp_path / "local" / "EduEscale"
    monkeypatch.delenv("LOCALAPPDATA")
    assert paths.legacy_data_directory() == tmp_path / "xdg" / "EduEscale"
    monkeypatch.delenv("XDG_STATE_HOME")
    monkeypatch.setattr(paths.Path, "home", lambda: tmp_path)
    assert paths.legacy_data_directory() == tmp_path / ".local" / "state" / "EduEscale"


def test_application_directories_fall_back_then_use_configured_paths(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(paths, "_data_directory", None)
    monkeypatch.setattr(paths, "_cache_directory", None)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "legacy"))
    legacy = tmp_path / "legacy" / "EduEscale"
    assert paths.application_data_directory() == legacy
    assert paths.application_cache_directory() == legacy
    paths.set_application_directories(tmp_path / "data", tmp_path / "cache")
    assert paths.application_data_directory() == tmp_path / "data"
    assert paths.application_cache_directory() == tmp_path / "cache"
