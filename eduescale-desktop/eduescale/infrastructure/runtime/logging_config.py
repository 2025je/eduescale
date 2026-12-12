"""Configure diagnostic output for the application."""

import ctypes
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Literal, TextIO

import structlog

from eduescale.infrastructure.runtime.paths import application_data_directory
from eduescale.infrastructure.runtime.type_guard import typechecked

MAX_LOG_BYTES = 5 * 1024 * 1024
LOG_BACKUP_COUNT = 3
LOG_FILE_NAME = "eduescale.log"

ConsoleFormat = Literal["text", "json"]
ColorMode = Literal["auto", "always", "never"]

_LEVEL_COLORS = {
    logging.DEBUG: "\x1b[36m",
    logging.WARNING: "\x1b[33m",
    logging.ERROR: "\x1b[31m",
    logging.CRITICAL: "\x1b[1;31m",
}


class _ConsoleHandler(logging.StreamHandler):
    def __init__(self, stream: TextIO, *, owns_stream: bool) -> None:
        super().__init__(stream)
        self._owns_stream = owns_stream

    def close(self) -> None:
        try:
            if self._owns_stream:
                self.stream.close()
        finally:
            super().close()


def _console_stream() -> tuple[TextIO | None, bool]:
    if sys.stderr is not None:
        return sys.stderr, False
    if sys.platform != "win32":
        return None, False

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    attach_console = kernel32.AttachConsole
    attach_console.argtypes = [ctypes.c_ulong]
    attach_console.restype = ctypes.c_int
    if not attach_console(0xFFFFFFFF):
        error = ctypes.get_last_error()
        if error == 6:  # The parent process has no console.
            return None, False
        if error != 5:  # Access denied also means this process already has a console.
            raise ctypes.WinError(error)
    return open("CONOUT$", "w", encoding="utf-8", errors="backslashreplace"), True


def console_output_stream() -> TextIO | None:
    if sys.stdout is not None:
        return sys.stdout
    try:
        stream, _ = _console_stream()
    except OSError:
        return None
    return stream


def _default_log_directory() -> Path:
    return application_data_directory() / "logs"


def _json_formatter() -> logging.Formatter:
    return structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=[
            structlog.stdlib.add_logger_name,
            structlog.stdlib.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.stdlib.ExtraAdder(),
        ],
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(ensure_ascii=False),
        ],
    )


class _TextFormatter(logging.Formatter):
    def __init__(self, *, color: bool) -> None:
        super().__init__("%(asctime)s %(levelname)s [%(name)s] %(message)s")
        self._color = color

    def format(self, record: logging.LogRecord) -> str:
        text = super().format(record)
        if not self._color:
            return text
        code = _LEVEL_COLORS.get(record.levelno, "")
        return f"{code}{text}\x1b[0m" if code else text


def _enable_windows_ansi(stream: TextIO) -> bool:
    try:
        import msvcrt

        handle = msvcrt.get_osfhandle(stream.fileno())
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        mode = ctypes.c_ulong()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        return bool(kernel32.SetConsoleMode(handle, mode.value | 0x0004))
    except (OSError, ValueError, AttributeError):
        return False


def _use_color(stream: TextIO, mode: ColorMode) -> bool:
    if mode == "never":
        return False
    if mode == "auto" and (
        os.environ.get("NO_COLOR") or os.environ.get("TERM") == "dumb"
    ):
        return False
    if mode == "auto" and not stream.isatty():
        return False
    if sys.platform == "win32":
        return _enable_windows_ansi(stream) or mode == "always"
    return True


@typechecked
def configure_logging(
    directory: Path | None = None,
    *,
    level: int = logging.INFO,
    log_file: Path | None = None,
    console: bool = True,
    console_format: ConsoleFormat = "text",
    color: ColorMode = "auto",
) -> Path:
    if log_file is not None:
        log_path = log_file
        log_directory = log_file.parent
    else:
        log_directory = _default_log_directory() if directory is None else directory
        log_path = log_directory / LOG_FILE_NAME
    log_directory.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger("eduescale")
    logger.setLevel(level)
    has_handler = any(
        isinstance(handler, RotatingFileHandler)
        and Path(handler.baseFilename) == log_path.resolve()
        for handler in logger.handlers
    )
    if not has_handler:
        handler = RotatingFileHandler(
            log_path,
            maxBytes=MAX_LOG_BYTES,
            backupCount=LOG_BACKUP_COUNT,
            encoding="utf-8",
        )
        handler.setFormatter(_json_formatter())
        logger.addHandler(handler)
    if console and not any(
        isinstance(handler, _ConsoleHandler) for handler in logger.handlers
    ):
        try:
            stream, owns_stream = _console_stream()
        except OSError:
            logger.exception("Could not open the diagnostic console.")
        else:
            if stream is not None:
                console_handler = _ConsoleHandler(stream, owns_stream=owns_stream)
                console_handler.setFormatter(
                    _json_formatter()
                    if console_format == "json"
                    else _TextFormatter(color=_use_color(stream, color))
                )
                logger.addHandler(console_handler)
    return log_path
