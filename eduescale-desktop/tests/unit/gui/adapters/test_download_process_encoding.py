import os
import subprocess
import sys

import pytest

from eduescale.gui.adapters.download_runner import download_process_environment

CHILD_CODE = "import sys; print('San Martín, Áncash, Huánuco, Mañana'); sys.stderr.write('Junín\\n')"
EXPECTED = "San Martín, Áncash, Huánuco, Mañana"


def _environment(variables: dict[str, str]) -> dict[str, str]:
    return {
        key: value
        for key, value in os.environ.items()
        if key not in ("PYTHONIOENCODING", "PYTHONUTF8")
    } | variables


def _run_child(variables: dict[str, str]) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        [sys.executable, "-c", CHILD_CODE],
        env=_environment(variables),
        capture_output=True,
        check=True,
    )


def test_download_environment_forces_utf8_output():
    variables = dict(
        entry.split("=", 1) for entry in download_process_environment().toStringList()
    )

    result = _run_child(
        {name: variables[name] for name in ("PYTHONIOENCODING", "PYTHONUTF8")}
    )

    assert result.stdout.decode("utf-8").strip() == EXPECTED
    assert result.stderr.decode("utf-8").strip() == "Junín"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows usa cp1252 en pipes")
def test_child_output_is_not_utf8_without_the_environment():
    result = _run_child({"PYTHONUTF8": "0", "PYTHONIOENCODING": ""})

    assert result.stdout.decode("utf-8", errors="replace").strip() != EXPECTED
