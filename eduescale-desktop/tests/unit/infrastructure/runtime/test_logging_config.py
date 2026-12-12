import io
import json
import logging
from logging.handlers import RotatingFileHandler

import pytest

from eduescale.infrastructure.runtime import logging_config
from eduescale.infrastructure.runtime.logging_config import (
    LOG_BACKUP_COUNT,
    MAX_LOG_BYTES,
    configure_logging,
)


def test_configures_a_rotating_file_handler(tmp_path):
    logger = logging.getLogger("eduescale")
    previous_handlers = tuple(logger.handlers)
    previous_level = logger.level
    log_path = tmp_path / "logs" / "eduescale.log"

    try:
        assert configure_logging(log_path.parent) == log_path
        logger.info("startup test message", extra={"operation": "search"})
        try:
            raise ValueError("example failure")
        except ValueError:
            logger.exception("operation failed")
        for handler in logger.handlers:
            handler.flush()

        entries = [
            json.loads(line)
            for line in log_path.read_text(encoding="utf-8").splitlines()
        ]
        assert entries[0]["event"] == "startup test message"
        assert entries[0]["logger"] == "eduescale"
        assert entries[0]["level"] == "info"
        assert entries[0]["operation"] == "search"
        assert entries[0]["timestamp"].endswith("Z")
        assert entries[1]["level"] == "error"
        assert "ValueError: example failure" in entries[1]["exception"]
        matching_handlers = [
            handler
            for handler in logger.handlers
            if isinstance(handler, RotatingFileHandler)
            and handler.baseFilename == str(log_path.resolve())
        ]
        assert len(matching_handlers) == 1
        assert matching_handlers[0].maxBytes == MAX_LOG_BYTES
        assert matching_handlers[0].backupCount == LOG_BACKUP_COUNT
        assert configure_logging(log_path.parent) == log_path
        assert (
            len(
                [
                    handler
                    for handler in logger.handlers
                    if isinstance(handler, RotatingFileHandler)
                    and handler.baseFilename == str(log_path.resolve())
                ]
            )
            == 1
        )
    finally:
        for handler in tuple(logger.handlers):
            if handler not in previous_handlers:
                logger.removeHandler(handler)
                handler.close()
        logger.setLevel(previous_level)


def test_log_rotation_preserves_json_entries(tmp_path, mocker):
    logger = logging.getLogger("eduescale")
    previous_handlers = tuple(logger.handlers)
    previous_level = logger.level
    mocker.patch.object(logging_config, "MAX_LOG_BYTES", 200)

    try:
        log_path = configure_logging(tmp_path)
        logger.info("first " + "x" * 80)
        logger.info("second " + "y" * 80)

        assert json.loads(log_path.read_text(encoding="utf-8"))["event"].startswith(
            "second "
        )
        backup = log_path.with_name(log_path.name + ".1")
        assert json.loads(backup.read_text(encoding="utf-8"))["event"].startswith(
            "first "
        )
    finally:
        for handler in tuple(logger.handlers):
            if handler not in previous_handlers:
                logger.removeHandler(handler)
                handler.close()
        logger.setLevel(previous_level)


def test_log_level_controls_written_events(tmp_path):
    logger = logging.getLogger("eduescale")
    previous_handlers = tuple(logger.handlers)
    previous_level = logger.level
    try:
        log_path = configure_logging(tmp_path, level=logging.DEBUG)
        logger.debug("debug enabled")
        configure_logging(tmp_path, level=logging.WARNING)
        logger.info("info filtered")
        logger.warning("warning enabled")
        for handler in logger.handlers:
            handler.flush()
        entries = [
            json.loads(line)["event"]
            for line in log_path.read_text(encoding="utf-8").splitlines()
        ]
        assert entries == ["debug enabled", "warning enabled"]
    finally:
        for handler in tuple(logger.handlers):
            if handler not in previous_handlers:
                logger.removeHandler(handler)
                handler.close()
        logger.setLevel(previous_level)


def test_console_output_obeys_level_and_is_not_duplicated(tmp_path, capsys):
    logger = logging.getLogger("eduescale")
    previous_handlers = tuple(logger.handlers)
    previous_level = logger.level
    try:
        configure_logging(tmp_path, level=logging.DEBUG)
        logger.debug("console debug")
        configure_logging(tmp_path, level=logging.WARNING)
        logger.info("console filtered")
        logging.getLogger("eduescale.child").warning("console warning")

        output = capsys.readouterr().err
        assert output.count("console debug") == 1
        assert output.count("console warning") == 1
        assert "console filtered" not in output
    finally:
        for handler in tuple(logger.handlers):
            if handler not in previous_handlers:
                logger.removeHandler(handler)
                handler.close()
        logger.setLevel(previous_level)


@pytest.mark.parametrize(
    ("attached", "error", "has_console"),
    [(True, 0, True), (False, 5, True), (False, 6, False)],
)
def test_windowed_process_uses_parent_console_when_available(
    mocker, monkeypatch, attached, error, has_console
):
    console = io.StringIO()
    kernel32 = mocker.Mock()
    kernel32.AttachConsole.return_value = attached
    mocker.patch.object(
        logging_config.ctypes, "WinDLL", return_value=kernel32, create=True
    )
    mocker.patch.object(
        logging_config.ctypes, "get_last_error", return_value=error, create=True
    )
    open_console = mocker.patch("builtins.open", return_value=console)

    with monkeypatch.context() as patch:
        patch.setattr(logging_config.sys, "stderr", None)
        patch.setattr(logging_config.sys, "platform", "win32")
        stream, owned = logging_config._console_stream()

    kernel32.AttachConsole.assert_called_once_with(0xFFFFFFFF)
    assert stream is (console if has_console else None)
    assert owned is has_console
    if has_console:
        open_console.assert_called_once_with(
            "CONOUT$", "w", encoding="utf-8", errors="backslashreplace"
        )
    else:
        open_console.assert_not_called()
    console.close()


@pytest.mark.parametrize("owned", [True, False])
def test_console_handler_closes_only_owned_stream(owned):
    stream = io.StringIO()
    handler = logging_config._ConsoleHandler(stream, owns_stream=owned)
    handler.close()
    assert stream.closed is owned
    if not owned:
        stream.close()


def test_logging_without_a_console_still_writes_to_file(tmp_path, mocker):
    logger = logging.getLogger("eduescale")
    previous_handlers = tuple(logger.handlers)
    previous_level = logger.level
    mocker.patch.object(logging_config, "_console_stream", return_value=(None, False))
    try:
        log_path = configure_logging(tmp_path)
        logger.info("file only")
        assert json.loads(log_path.read_text(encoding="utf-8"))["event"] == "file only"
    finally:
        for handler in tuple(logger.handlers):
            if handler not in previous_handlers:
                logger.removeHandler(handler)
                handler.close()
        logger.setLevel(previous_level)


def test_console_open_error_is_recorded_in_log_file(tmp_path, mocker):
    logger = logging.getLogger("eduescale")
    previous_handlers = tuple(logger.handlers)
    previous_level = logger.level
    mocker.patch.object(
        logging_config, "_console_stream", side_effect=OSError("console unavailable")
    )
    try:
        log_path = configure_logging(tmp_path)
        entry = json.loads(log_path.read_text(encoding="utf-8"))
        assert entry["event"] == "Could not open the diagnostic console."
        assert "console unavailable" in entry["exception"]
    finally:
        for handler in tuple(logger.handlers):
            if handler not in previous_handlers:
                logger.removeHandler(handler)
                handler.close()
        logger.setLevel(previous_level)
