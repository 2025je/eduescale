from dataclasses import dataclass
from pathlib import Path

import psutil


@dataclass(frozen=True)
class ResourceDiagnostics:
    process_memory_bytes: int
    system_memory_used_bytes: int
    system_memory_total_bytes: int
    disk_free_bytes: int
    disk_total_bytes: int


def read_resource_diagnostics(
    data_directory: Path, process: psutil.Process | None = None
) -> ResourceDiagnostics:
    if process is None:
        process = psutil.Process()
    memory = psutil.virtual_memory()
    disk = psutil.disk_usage(str(data_directory))
    return ResourceDiagnostics(
        process_memory_bytes=process.memory_info().rss,
        system_memory_used_bytes=memory.total - memory.available,
        system_memory_total_bytes=memory.total,
        disk_free_bytes=disk.free,
        disk_total_bytes=disk.total,
    )


def format_bytes(value: int) -> str:
    return f"{value / (1024**3):.2f} GiB"
