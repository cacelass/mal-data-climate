"""Catalogo de regiones: el area de trabajo se pide al catalogo, no al codigo.

Una region (pais, distrito, provincia, region de la OMS...) es una entrada del
catalogo versionado ``data/catalog/regions.v1.json``: id, nombre, nivel, pais,
bbox, resolucion de la rejilla y, si se conoce, el poligono GeoJSON. El codigo
no inventa regiones: las pide al catalogo.

    from mal_data_climate.data.regions import get_region, list_regions

    region = get_region("ghana")
    aoi = region.aoi()      # AOI con el bbox (y el poligono, si lo hay)
    grid = region.grid()    # Grid a la resolucion que dice el catalogo

El bbox es siempre la caja que envuelve la geometria (si la hay): el poligono
manda y la caja se deriva de el. La geometria de un distrito llega simplificada
en el propio JSON (campo ``geometry_note``): no son los limites oficiales.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

import numpy as np
from rasterio import transform as rio_transform

# bbox = (oeste, sur, este, norte) en lon/lat
BBox = tuple[float, float, float, float]

#: Catalogo de regiones del repo (va dentro del paquete).
CATALOG_PATH = Path(__file__).resolve().parent / "catalog" / "regions.v1.json"


# ─────────────────────────────────────────────────────────────────────────────
#  Geometria
# ─────────────────────────────────────────────────────────────────────────────
def _geometry_points(geometry: dict[str, Any]) -> Iterator[tuple[float, float]]:
    """Vertices (lon, lat) de un Polygon o MultiPolygon GeoJSON."""
    kind = geometry.get("type")
    coordinates = geometry.get("coordinates") or []
    if kind == "Polygon":
        rings: list[Any] = list(coordinates)
    elif kind == "MultiPolygon":
        rings = [ring for polygon in coordinates for ring in polygon]
    else:
        raise ValueError(f"geometria no soportada: {kind!r} (solo Polygon y MultiPolygon)")
    for ring in rings:
        for point in ring:
            yield float(point[0]), float(point[1])


def geometry_bbox(geometry: dict[str, Any]) -> BBox:
    """Caja (oeste, sur, este, norte) que envuelve una geometria GeoJSON."""
    points = list(_geometry_points(geometry))
    if not points:
        raise ValueError("la geometria no tiene vertices")
    longitudes = [point[0] for point in points]
    latitudes = [point[1] for point in points]
    return (min(longitudes), min(latitudes), max(longitudes), max(latitudes))


# ─────────────────────────────────────────────────────────────────────────────
#  AOI y rejilla
# ─────────────────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class AOI:
    """Area de interes: bbox en lon/lat (oeste, sur, este, norte).

    Con geometria (poligono GeoJSON), el bbox es su bounding box: el poligono
    manda y la caja se deriva de el.
    """

    slug: str
    bbox: BBox
    crs: str = "EPSG:4326"
    geometry: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        if self.geometry is not None:
            object.__setattr__(self, "bbox", geometry_bbox(self.geometry))

    @property
    def west(self) -> float:
        return float(self.bbox[0])

    @property
    def south(self) -> float:
        return float(self.bbox[1])

    @property
    def east(self) -> float:
        return float(self.bbox[2])

    @property
    def north(self) -> float:
        return float(self.bbox[3])

    def as_list(self) -> list[float]:
        return [float(v) for v in self.bbox]


@dataclass(frozen=True)
class Grid:
    """Rejilla regular en lon/lat. Las coordenadas son centros de celda."""

    resolution: float
    bbox: BBox
    crs: str = "EPSG:4326"

    @property
    def n_rows(self) -> int:
        return int(round((self.bbox[3] - self.bbox[1]) / self.resolution))

    @property
    def n_cols(self) -> int:
        return int(round((self.bbox[2] - self.bbox[0]) / self.resolution))

    @property
    def lat(self) -> np.ndarray:
        """Centros de celda de norte a sur (lat descendente, como CHIRPS)."""
        return self.bbox[3] - self.resolution * (np.arange(self.n_rows) + 0.5)

    @property
    def lon(self) -> np.ndarray:
        """Centros de celda de oeste a este."""
        return self.bbox[0] + self.resolution * (np.arange(self.n_cols) + 0.5)

    @property
    def transform(self) -> Any:
        return rio_transform.from_origin(self.bbox[0], self.bbox[3], self.resolution, self.resolution)

    def as_list(self) -> list[float]:
        return [float(v) for v in self.bbox]


# ─────────────────────────────────────────────────────────────────────────────
#  Region
# ─────────────────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Region:
    """Una entrada del catalogo: pais, distrito, provincia, region de la OMS..."""

    id: str
    name: str
    level: str
    country: str
    bbox: BBox
    grid_resolution: float
    geometry: dict[str, Any] | None = None
    geometry_note: str | None = None
    catalog_version: int = 1

    def aoi(self) -> AOI:
        """El AOI de la region: su bbox y, si lo hay, su poligono."""
        return AOI(slug=self.id, bbox=self.bbox, geometry=self.geometry)

    def grid(self) -> Grid:
        """La rejilla de trabajo de la region."""
        return Grid(resolution=self.grid_resolution, bbox=self.bbox)


# ─────────────────────────────────────────────────────────────────────────────
#  Catalogo
# ─────────────────────────────────────────────────────────────────────────────
def load_catalog(path: Path | str | None = None) -> dict[str, Any]:
    """Lee el catalogo de regiones del JSON del repo."""
    target = Path(path) if path is not None else CATALOG_PATH
    payload = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"el catalogo {target} no es un objeto JSON")
    return payload


def catalog_version(path: Path | str | None = None) -> int:
    """Version del catalogo (la que se registra en el manifest)."""
    return int(load_catalog(path).get("catalog_version", 0))


def list_regions(path: Path | str | None = None) -> list[Region]:
    """Todas las regiones del catalogo, en el orden del fichero."""
    payload = load_catalog(path)
    version = int(payload.get("catalog_version", 0))
    regions: list[Region] = []
    for entry in payload.get("regions", []):
        geometry = entry.get("geometry")
        regions.append(
            Region(
                id=str(entry["id"]),
                name=str(entry["name"]),
                level=str(entry["level"]),
                country=str(entry["country"]),
                bbox=geometry_bbox(geometry) if geometry else _bbox_of(entry),
                grid_resolution=float(entry["grid_resolution"]),
                geometry=geometry,
                geometry_note=entry.get("geometry_note"),
                catalog_version=version,
            )
        )
    return regions


def get_region(region_id: str, path: Path | str | None = None) -> Region:
    """La region con ese id.

    Si no existe, un KeyError con la lista de ids del catalogo: un id mal
    escrito tiene que decir que ids hay.
    """
    regions = list_regions(path)
    for region in regions:
        if region.id == region_id:
            return region
    known = ", ".join(region.id for region in regions)
    raise KeyError(f"no hay ninguna region con id {region_id!r} en el catalogo (ids: {known})")


def _bbox_of(entry: dict[str, Any]) -> BBox:
    """La caja del JSON de una region (si no tiene poligono)."""
    values = [float(value) for value in entry["bbox"]]
    if len(values) != 4:
        raise ValueError(f"el bbox de la region {entry.get('id')!r} no tiene 4 valores")
    return (values[0], values[1], values[2], values[3])
