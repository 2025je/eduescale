"""Registra la procedencia conocida y las huellas de los datos incluidos."""

import hashlib
import json
from datetime import date
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[2] / "eduescale" / "gui" / "assets"
FILES = (
    "districts_map.json",
    "districts_map_hierarchy.json",
    "boundaries_index.json",
    "limites.pmtiles",
    "district_plazas.json",
)


def build_provenance(assets: Path, recorded_at: str) -> dict:
    districts = json.loads((assets / FILES[0]).read_text(encoding="utf-8"))
    plazas = json.loads((assets / FILES[4]).read_text(encoding="utf-8"))
    district_metadata = districts["metadata"]
    plaza_metadata = plazas["metadata"]
    laws = sorted(
        {
            feature["properties"]["boundary_source"]
            for feature in districts["features"]
            if feature["properties"]["boundary_quality"] != "official"
        }
    )
    return {
        "version": 1,
        "registered_at": recorded_at,
        "sources": {
            "districts": {
                "provider": district_metadata.get("official_source_provider")
                or (
                    "INEI"
                    if district_metadata.get("official_source")
                    == "https://ide.inei.gob.pe/files/Distrito.rar"
                    else None
                ),
                "url": district_metadata["official_source"],
                "version": district_metadata["official_source_version"],
                "source_date": district_metadata.get("source_date"),
                "source_sha256": district_metadata.get("source_sha256"),
                "generated_at": district_metadata.get("generated"),
                "derived_boundaries": laws,
            },
            "plazas": {
                "provider": plaza_metadata["source"],
                "url": "https://overpass-api.de/api/interpreter",
                "version": None,
                "source_date": plaza_metadata.get("osm_data_timestamp"),
                "source_sha256": plaza_metadata.get("source_sha256"),
                "generated_at": plaza_metadata["generated"],
            },
        },
        "artifacts": {
            name: hashlib.sha256((assets / name).read_bytes()).hexdigest()
            for name in FILES
        },
    }


def main() -> None:
    provenance = build_provenance(ASSETS, date.today().isoformat())
    output = ASSETS / "geographic_provenance.json"
    output.write_text(
        json.dumps(provenance, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Procedencia registrada en {output}")


if __name__ == "__main__":
    main()
