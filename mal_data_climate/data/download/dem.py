"""Copernicus DEM GLO-30 (Copernicus DEM 2021) via Planetary Computer.

El DEM se sirve como COG de 1 grado (3600x3600 px, int16, ~30 m) en Azure.
Las URLs necesitan firma SAS: sin ella Azure responde 409. La firma caduca a
~24 h, asi que se pide justo antes de descargar.

El mosaico del AOI sale a ~30 m: 7 grados son 25 200 px de lado, 1.2 GB en
int16. Se escribe tile a tile para no meter eso en RAM.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

import numpy as np

from mal_data_climate.data.download.base import (
    BBox,
    DEFAULT_WORKERS,
    GRID_CHIRPS,
    Grid,
    raster_to_grid,
    sign_all,
    stac_items,
    utc_now,
    window_to_grid,
    write_manifest_entry,
    write_mosaic,
)
from mal_data_climate.data.regions import AOI, get_region

if TYPE_CHECKING:
    from mal_data_climate.data.window import Window

DEM_COLLECTION = "cop-dem-glo-30"
DEM_ASSET = "data"
DEM_SOURCE = "https://planetarycomputer.microsoft.com/api/stac/v1/collections/cop-dem-glo-30"
DEM_LICENSE = "Copernicus DEM License (EU) — free, full and open"
DEM_ATTRIBUTION = "Copernicus DEM 2021 — ESA/DLR e-COPERNICUS, processed by Microsoft Planetary Computer"

#: Valor de "sin dato" del Copernicus DEM.
DEM_NODATA = -32768


def download_dem(
    bbox: BBox,
    out_path: Path | str,
    workers: int = DEFAULT_WORKERS,
    *,
    force: bool = False,
    progress: Callable[[str], None] | None = print,
) -> Path:
    """Descarga el DEM del AOI y lo mosaica en un GeoTIFF int16 (EPSG:4326)."""
    destination = Path(out_path)
    if destination.exists() and destination.stat().st_size > 0 and not force:
        if progress:
            progress(f"  DEM ya existe: {destination} (usa --force para rehacerlo)")
        return destination

    items = stac_items(DEM_COLLECTION, bbox, asset=DEM_ASSET)
    if not items:
        raise RuntimeError(f"El STAC no devuelve tiles de {DEM_COLLECTION} para el bbox {bbox}")
    if progress:
        progress(f"  DEM: {len(items)} tiles de 1 grado")

    signed = sign_all([item.href for item in items])
    tiles = [replace(item, href=href) for item, href in zip(items, signed)]

    write_mosaic(
        tiles,
        bbox,
        destination,
        dtype="int16",
        nodata=DEM_NODATA,
        workers=workers,
        progress=progress,
        force=force,
    )
    write_manifest_entry(
        "dem",
        source_url=DEM_SOURCE,
        retrieved_at=utc_now(),
        bbox=list(bbox),
        crs="EPSG:4326",
        license_=DEM_LICENSE,
        attribution=DEM_ATTRIBUTION,
        files=[destination],
    )
    return destination


def dem_to_grid(path: Path | str, grid: Grid = GRID_CHIRPS) -> np.ndarray:
    """Elevacion media por celda de la rejilla (m en el nivel del mar)."""
    return raster_to_grid(path, grid, agg="mean", nodata=float(DEM_NODATA))


def _aoi_grid(aoi: AOI) -> Grid:
    """La rejilla de trabajo del AOI (la resolucion de su region del catalogo)."""
    try:
        resolution = get_region(aoi.slug).grid_resolution
    except KeyError:
        resolution = GRID_CHIRPS.resolution
    return Grid(resolution=resolution, bbox=aoi.bbox)


def load_dem_window(aoi: AOI, cache_dir: Path | str | None = None) -> list[Window]:
    """Ventana del DEM a resolucion nativa (30 m), un ``Window`` por tile.

    Un AOI de varios grados no cabe en RAM a 30 m (Ghana son ~1,8 GB), asi que
    no se monta el mosaico nativo: se devuelve una ventana por tile STAC, ya
    recortada al AOI. Para la rejilla derivada usar `load_dem_grid`.
    """
    from mal_data_climate.data.window import read_stac_windows

    items = stac_items(DEM_COLLECTION, aoi.bbox, asset=DEM_ASSET)
    if not items:
        raise RuntimeError(f"El STAC no devuelve tiles de {DEM_COLLECTION} para el bbox {aoi.bbox}")
    return read_stac_windows(items, aoi.bbox, product="dem", crs=aoi.crs, cache_dir=cache_dir)


def load_dem_grid(
    aoi: AOI,
    cache_dir: Path | str | None = None,
    *,
    provenance: dict[str, Any] | None = None,
) -> np.ndarray:
    """Elevacion media por celda de la rejilla, leyendo los COG por ventana.

    Agrega por tile e incrementalmente en ``float64`` (suma y conteo), sin
    materializar el mosaico nativo. El resultado coincide con
    `dem_to_grid` sobre el mosaico local; ``provenance`` (si se pasa) se
    rellena con los ``hrefs`` leidos, las ventanas, los bytes y la cache.
    """
    grid = _aoi_grid(aoi)
    items = stac_items(DEM_COLLECTION, aoi.bbox, asset=DEM_ASSET)
    if not items:
        raise RuntimeError(f"El STAC no devuelve tiles de {DEM_COLLECTION} para el bbox {aoi.bbox}")

    sums = np.zeros((grid.n_rows, grid.n_cols), dtype=np.float64)
    counts = np.zeros((grid.n_rows, grid.n_cols), dtype=np.int64)
    if provenance is not None:
        provenance.update({"hrefs": [], "window": [], "array_bytes": 0, "cache_hit": True})

    from mal_data_climate.data.window import read_stac_windows, record_provenance

    for window in read_stac_windows(items, aoi.bbox, product="dem", crs=aoi.crs, cache_dir=cache_dir):
        values, count = window_to_grid(window.array, window.transform, grid, agg="mean", nodata=float(DEM_NODATA))
        valid = count > 0
        sums[valid] += values[valid] * count[valid]
        counts[valid] += count[valid]
        if provenance is not None:
            record_provenance(provenance, window)

    result = np.full((grid.n_rows, grid.n_cols), np.nan, dtype=np.float64)
    valid = counts > 0
    result[valid] = sums[valid] / counts[valid]
    return result
