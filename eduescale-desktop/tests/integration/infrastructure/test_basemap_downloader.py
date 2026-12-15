from datetime import date

import httpx
import pytest

from eduescale.application.errors import SearchCancelled
from eduescale.infrastructure.basemap import downloader


def test_latest_build_searches_backwards_after_network_errors(mocker):
    head = mocker.patch.object(
        downloader.httpx,
        "head",
        side_effect=[
            httpx.ConnectError("offline"),
            httpx.Response(404),
            httpx.Response(200),
        ],
    )
    assert downloader.latest_build_url(date(2026, 1, 2)).endswith("/20251231.pmtiles")
    assert head.call_count == 3


def test_latest_build_fails_when_no_recent_build_exists(mocker):
    head = mocker.patch.object(
        downloader.httpx, "head", return_value=httpx.Response(404)
    )
    with pytest.raises(ValueError, match="compilación reciente"):
        downloader.latest_build_url(date(2026, 1, 2))
    assert head.call_count == downloader.BUILD_LOOKBACK_DAYS


def test_assets_skip_existing_files_and_download_remaining(tmp_path, mocker):
    files = downloader.BasemapFiles(tmp_path)
    paths = ["fonts/Noto Sans Regular/0-255.pbf", "sprites/v4/light.png"]
    existing = tmp_path / paths[0]
    existing.parent.mkdir(parents=True)
    existing.write_bytes(b"existing")
    requests = []

    def handle(request):
        requests.append(request)
        return httpx.Response(200, content=b"sprite")

    client = httpx.Client(transport=httpx.MockTransport(handle))
    mocker.patch.object(downloader, "_asset_paths", return_value=paths)
    mocker.patch.object(downloader.httpx, "Client", return_value=client)
    downloader._download_assets(files, lambda: False)

    assert existing.read_bytes() == b"existing"
    assert (tmp_path / paths[1]).read_bytes() == b"sprite"
    assert len(requests) == 1
    assert str(requests[0].url).endswith(paths[1])


def test_downloads_required_glyphs_and_sprites(tmp_path, mocker):
    requests = []

    def handle(request):
        requests.append(str(request.url))
        return httpx.Response(200, content=b"asset")

    client = httpx.Client(transport=httpx.MockTransport(handle))
    mocker.patch.object(downloader.httpx, "Client", return_value=client)
    downloader._download_assets(downloader.BasemapFiles(tmp_path), lambda: False)

    assert len(requests) == 21
    assert (
        tmp_path / "fonts" / "Noto Sans Regular" / "0-255.pbf"
    ).read_bytes() == b"asset"
    assert (tmp_path / "sprites" / "v4" / "dark@2x.png").read_bytes() == b"asset"
    assert any("Noto%20Sans%20Regular" in url for url in requests)


def test_assets_stop_on_cancellation_or_http_error(tmp_path, mocker):
    mocker.patch.object(downloader, "_asset_paths", return_value=["a", "b"])
    mocker.patch.object(downloader.time, "sleep")
    client_type = httpx.Client
    mocker.patch.object(
        downloader.httpx,
        "Client",
        side_effect=lambda **_: client_type(
            transport=httpx.MockTransport(lambda request: httpx.Response(500))
        ),
    )
    with pytest.raises(SearchCancelled):
        downloader._download_assets(downloader.BasemapFiles(tmp_path), lambda: True)
    assert not list(tmp_path.iterdir())

    with pytest.raises(httpx.HTTPStatusError):
        downloader._download_assets(downloader.BasemapFiles(tmp_path), lambda: False)
    assert not list(tmp_path.iterdir())


def test_asset_retries_transient_error_with_retry_after(tmp_path, mocker):
    mocker.patch.object(downloader, "_asset_paths", return_value=["a"])
    sleep = mocker.patch.object(downloader.time, "sleep")
    calls = []

    def handle(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "2"})
        return httpx.Response(200, content=b"asset")

    client = httpx.Client(transport=httpx.MockTransport(handle))
    mocker.patch.object(downloader.httpx, "Client", return_value=client)
    downloader._download_assets(downloader.BasemapFiles(tmp_path), lambda: False)
    assert len(calls) == 2
    assert sum(call.args[0] for call in sleep.call_args_list) == pytest.approx(2)
    assert (tmp_path / "a").read_bytes() == b"asset"


def test_asset_permanent_error_is_not_retried(tmp_path, mocker):
    mocker.patch.object(downloader, "_asset_paths", return_value=["a"])
    calls = []

    def handle(request):
        calls.append(request)
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handle))
    mocker.patch.object(downloader.httpx, "Client", return_value=client)
    with pytest.raises(httpx.HTTPStatusError):
        downloader._download_assets(downloader.BasemapFiles(tmp_path), lambda: False)
    assert len(calls) == 1
    assert not (tmp_path / "a").exists()


def test_asset_connection_failures_exhaust_retries(tmp_path, mocker):
    mocker.patch.object(downloader, "_asset_paths", return_value=["a"])
    mocker.patch.object(downloader.time, "sleep")
    calls = []

    def handle(request):
        calls.append(request)
        raise httpx.ConnectError("offline", request=request)

    client = httpx.Client(transport=httpx.MockTransport(handle))
    mocker.patch.object(downloader.httpx, "Client", return_value=client)
    with pytest.raises(httpx.ConnectError, match="offline"):
        downloader._download_assets(downloader.BasemapFiles(tmp_path), lambda: False)
    assert len(calls) == downloader.ASSET_RETRIES + 1
    assert not (tmp_path / "a").exists()


def test_asset_retry_can_be_cancelled_during_backoff(tmp_path, mocker):
    mocker.patch.object(downloader, "_asset_paths", return_value=["a"])
    cancelled = False

    def stop(_):
        nonlocal cancelled
        cancelled = True

    mocker.patch.object(downloader.time, "sleep", side_effect=stop)
    client = httpx.Client(
        transport=httpx.MockTransport(lambda request: httpx.Response(503))
    )
    mocker.patch.object(downloader.httpx, "Client", return_value=client)
    with pytest.raises(SearchCancelled):
        downloader._download_assets(
            downloader.BasemapFiles(tmp_path), lambda: cancelled
        )
    assert not (tmp_path / "a").exists()


@pytest.mark.parametrize(("requested", "expected"), [(2, 4), (30, 14)])
def test_download_writes_manifest_only_after_extract(
    tmp_path, mocker, requested, expected
):
    files = downloader.BasemapFiles(tmp_path)
    files.manifest.write_text('{"max_zoom": 7}', encoding="utf-8")
    mocker.patch.object(downloader, "_download_assets")
    reader = mocker.patch.object(downloader, "RangeReader").return_value
    plan = mocker.patch.object(downloader, "plan_extract").return_value

    def write_extract(reader_arg, plan_arg, target, bounds, zoom, cancelled, progress):
        assert not files.manifest.exists()
        assert (reader_arg, plan_arg, zoom) == (reader, plan, expected)
        target.write_bytes(b"archive")

    mocker.patch.object(downloader, "write_extract", side_effect=write_extract)
    downloader.download_basemap(
        files,
        lambda: False,
        lambda *_: None,
        max_zoom=requested,
        build_url="https://example.test/map",
    )
    assert files.is_complete()
    assert files.max_zoom() == expected


def test_failed_download_removes_old_manifest(tmp_path, mocker):
    files = downloader.BasemapFiles(tmp_path)
    files.manifest.write_text('{"max_zoom": 7}', encoding="utf-8")
    files.pmtiles.write_bytes(b"old")
    mocker.patch.object(downloader, "_download_assets", side_effect=SearchCancelled)
    with pytest.raises(SearchCancelled):
        downloader.download_basemap(files, lambda: True, lambda *_: None)
    assert not files.is_complete()
    assert files.max_zoom() == 0
    assert files.pmtiles.read_bytes() == b"old"
