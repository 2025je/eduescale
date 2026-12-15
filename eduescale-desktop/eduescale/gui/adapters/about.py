import json
from functools import cache
from typing import Any

from eduescale.gui.adapters.resources import read_resource_bytes


@cache
def load_about_info() -> dict[str, Any]:
    notices = json.loads(read_resource_bytes("assets/legal/third_party.json"))
    geographic = json.loads(read_resource_bytes("assets/geographic_provenance.json"))
    application = dict(notices["application"])
    application["licenseText"] = read_resource_bytes("assets/legal/LICENSE.txt").decode(
        "utf-8"
    )
    return {
        "application": application,
        "components": notices["components"],
        "geographicSources": geographic["sources"],
    }
