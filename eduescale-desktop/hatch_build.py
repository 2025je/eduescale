import importlib.util
import sys
from pathlib import Path

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


class CustomBuildHook(BuildHookInterface):
    def initialize(self, version, build_data):
        root = Path(self.root)
        path = root / "scripts" / "maintenance" / "resource_fingerprint.py"
        spec = importlib.util.spec_from_file_location("resource_fingerprint", path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"No se pudo cargar {path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        reason = module.stale_reason(root)
        if reason:
            print(
                f"ADVERTENCIA: resources.rcc puede estar desactualizado: {reason}. "
                "Ejecuta python -m scripts.maintenance.compile_resources.",
                file=sys.stderr,
            )
