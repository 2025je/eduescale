import json
from pathlib import Path

from eduescale_contracts.snapshot_v1 import snapshot_line_schema

destination = (
    Path(__file__).resolve().parents[1]
    / "python"
    / "eduescale_contracts"
    / "schemas"
    / "snapshot-v1.schema.json"
)
destination.parent.mkdir(parents=True, exist_ok=True)
destination.write_text(
    json.dumps(snapshot_line_schema(), ensure_ascii=False, indent=2) + "\n",
    encoding="utf-8",
)
