import os
import subprocess
import sys
from pathlib import Path


def downloader_command() -> list[str]:
    if getattr(sys, "frozen", False):
        executable = (
            "eduescale-downloader.exe"
            if sys.platform == "win32"
            else "eduescale-downloader"
        )
        return [
            str(
                Path(sys.executable).resolve().parent
                / "eduescale-downloader"
                / executable
            )
        ]
    return [sys.executable, "-m", "eduescale_downloader.worker"]


def run_downloader(
    arguments: list[str], *, timeout: float = 180
) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment["PYTHONUTF8"] = "1"
    environment["PYTHONIOENCODING"] = "utf-8"
    result = subprocess.run(
        [*downloader_command(), *arguments],
        capture_output=True,
        env=environment,
        timeout=timeout,
        check=False,
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
    )
    return subprocess.CompletedProcess(
        result.args,
        result.returncode,
        result.stdout.decode("utf-8"),
        result.stderr.decode("utf-8"),
    )
