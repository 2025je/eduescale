"""Genera ``district_plazas.json``: la Plaza de Armas de cada distrito.

Consulta OpenStreetMap (Overpass) una sola vez y asigna cada candidato a su
distrito con los límites de ``districts_map.json``. Si un distrito no tiene
plaza, se usa la localidad que lleva su nombre y, en último caso, un punto
interior del distrito. El resultado es offline: la aplicación solo lee el JSON.

Datos © colaboradores de OpenStreetMap (ODbL).
"""

import hashlib
import json
import re
import unicodedata
from datetime import date
from pathlib import Path
from typing import Annotated, Any

import requests
import typer
from shapely.geometry import Point, shape
from shapely.strtree import STRtree

ASSETS = Path(__file__).resolve().parents[2] / "eduescale" / "gui" / "assets"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"
QUERY = """
[out:json][timeout:300];
area["ISO3166-1"="PE"][admin_level=2]->.pe;
(
  nwr(area.pe)["name"~"^Plaza (de )?(Armas|Principal|Mayor)",i];
  node(area.pe)["place"~"^(city|town|village)$"]["name"];
);
out center tags;
"""
PLAZA_NAME = re.compile(r"^plaza (de )?(armas|principal|mayor)\b", re.IGNORECASE)
REJECTED_TAGS = ("shop", "tourism", "building", "amenity", "office", "railway")
KIND_PLAZA, KIND_LOCALITY, KIND_CENTER = 0, 1, 2


def normalize(text: str) -> str:
    stripped = unicodedata.normalize("NFD", text)
    letters = "".join(c for c in stripped if unicodedata.category(c) != "Mn")
    return re.sub(r"[^A-Z0-9]+", " ", letters.upper()).strip()


def plaza_rank(name: str) -> int:
    folded = normalize(name)
    if folded == "PLAZA DE ARMAS":
        return 0
    if folded.startswith(("PLAZA DE ARMAS", "PLAZA ARMAS")):
        return 1
    return 2


def element_point(element: dict[str, Any]) -> Point | None:
    center = element.get("center") or element
    lon, lat = center.get("lon"), center.get("lat")
    if lon is None or lat is None:
        return None
    return Point(float(lon), float(lat))


def fetch_data() -> dict[str, Any]:
    response = requests.post(
        OVERPASS_URL,
        data={"data": QUERY},
        headers={
            "User-Agent": "eduescale-desktop/district-plazas",
            "Accept": "application/json",
        },
        timeout=600,
    )
    response.raise_for_status()
    return response.json()


def load_districts(path: Path) -> list[tuple[str, str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return [
        (
            str(feature["properties"]["ubigeo"]),
            str(feature["properties"]["district"]),
            shape(feature["geometry"]),
        )
        for feature in data["features"]
    ]


def build(
    districts: list[tuple[str, str, Any]], elements: list[dict[str, Any]]
) -> tuple[dict[str, list[float | int]], dict[int, int]]:
    geometries = [geometry for _, _, geometry in districts]
    tree = STRtree(geometries)
    plazas: dict[int, list[tuple[int, Point]]] = {}
    localities: dict[int, list[tuple[str, Point]]] = {}

    for element in elements:
        tags = element.get("tags") or {}
        name = str(tags.get("name", ""))
        point = element_point(element)
        if point is None or not name:
            continue
        is_plaza = bool(PLAZA_NAME.match(name))
        if is_plaza and any(tag in tags for tag in REJECTED_TAGS):
            continue
        for index in tree.query(point, predicate="intersects"):
            if is_plaza:
                plazas.setdefault(int(index), []).append((plaza_rank(name), point))
            elif "place" in tags:
                localities.setdefault(int(index), []).append((normalize(name), point))

    result: dict[str, list[float | int]] = {}
    counts = {KIND_PLAZA: 0, KIND_LOCALITY: 0, KIND_CENTER: 0}
    for index, (ubigeo, name, geometry) in enumerate(districts):
        anchor = geometry.representative_point()
        folded = normalize(name)
        same_name = [p for n, p in localities.get(index, []) if n == folded]
        if same_name:
            anchor = same_name[0]
        if index in plazas:
            _, point = min(
                plazas[index], key=lambda item: (item[0], item[1].distance(anchor))
            )
            kind = KIND_PLAZA
        elif same_name:
            point, kind = same_name[0], KIND_LOCALITY
        else:
            point, kind = geometry.representative_point(), KIND_CENTER
        result[ubigeo] = [round(point.x, 6), round(point.y, 6), kind]
        counts[kind] += 1
    return result, counts


def main(
    districts: Annotated[Path, typer.Option("--districts")] = ASSETS
    / "districts_map.json",
    output: Annotated[Path, typer.Option("--output")] = ASSETS / "district_plazas.json",
    cache: Annotated[
        Path | None, typer.Option("--cache", help="JSON de Overpass ya descargado.")
    ] = None,
) -> None:
    if cache and cache.is_file():
        source_data = json.loads(cache.read_text(encoding="utf-8"))
    else:
        source_data = fetch_data()
        if cache:
            cache.write_text(json.dumps(source_data), encoding="utf-8")
    elements = source_data["elements"]
    loaded = load_districts(districts)
    plazas, counts = build(loaded, elements)
    missing = {ubigeo for ubigeo, _, _ in loaded} - set(plazas)
    if missing:
        raise typer.BadParameter(f"Faltan distritos: {sorted(missing)[:5]}")
    payload = {
        "metadata": {
            "source": "OpenStreetMap contributors (ODbL)",
            "generated": date.today().isoformat(),
            "osm_data_timestamp": source_data.get("osm3s", {}).get(
                "timestamp_osm_base"
            ),
            "source_sha256": hashlib.sha256(
                json.dumps(
                    source_data,
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode("utf-8")
            ).hexdigest(),
            "kinds": ["plaza", "localidad", "centro"],
            "district_count": len(plazas),
            "by_kind": {
                "plaza": counts[KIND_PLAZA],
                "localidad": counts[KIND_LOCALITY],
                "centro": counts[KIND_CENTER],
            },
        },
        "districts": plazas,
    }
    output.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    typer.echo(f"{len(plazas)} distritos: {payload['metadata']['by_kind']}")


if __name__ == "__main__":
    typer.run(main)
