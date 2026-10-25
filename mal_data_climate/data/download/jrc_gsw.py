"""JRC Global Surface Water v1.3 (Pekel et al. 2016) via Planetary Computer.

El GSW se sirve en tiles de 10 grados (40 000 x 40 000 px, ~30 m) con un
COG por producto: occurrence, change, extent, recurrence, seasonality y
transitions. Mismas reglas que el DEM: firma SAS obligatoria y lectura por
ventana.

Para el AOI de Ghana (7 x 7 grados) el mosaico de `occurrence` sale a
28 000 x 28 000 px uint8, unos 780 MB.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Sequence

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

GSW_COLLECTION = "jrc-gsw"
GSW_SOURCE = "https://planetarycomputer.microsoft.com/api/stac/v1/collections/jrc-gsw"
GSW_LICENSE = "CC-BY-4.0"
GSW_ATTRIBUTION = "JRC Global Surface Water v1.3 — Pekel et al. 2016, Nature 540:418-422"

#: Productos disponibles en la coleccion STAC.
GSW_PRODUCTS = ("occurrence", "change", "extent", "recurrence", "seasonality", "transitions")

#: En los COG del GSW el 255 significa "sin dato" (no viene como tag nodata).
GSW_NODATA = 255

#: Prefijo de los ficheros de salida.
GSW_SLUG = "ghana"


def download_jrc_gsw(
    bbox: BBox,
    products: Sequence[str] = GSW_PRODUCTS,
    out_dir: Path | str = "data/raw/jrc_gsw",
    workers: int = DEFAULT_WORKERS,
    *,
    force: bool = False,
    progress: Callable[[str], None] | None = print,
) -> list[Path]:
    """Descarga los productos del GSW del AOI y los mosaica en GeoTIFFs."""
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)

    written: list[Path] = []
    for product in products:
        destination = directory / f"{GSW_SLUG}_gsw_{product}.tif"
        if destination.exists() and destination.stat().st_size > 0 and not force:
            if progress:
                progress(f"  GSW {product} ya existe: {destination} (usa --force para rehacerlo)")
            written.append(destination)
            continue

        items = stac_items(GSW_COLLECTION, bbox, asset=product)
        if not items:
            raise RuntimeError(f"El STAC no devuelve tiles de {GSW_COLLECTION} para el bbox {bbox}")
        if progress:
            progress(f"  GSW {product}: {len(items)} tiles de 10 grados")

        signed = sign_all([item.href for item in items])
        tiles = [replace(item, href=href) for item, href in zip(items, signed)]

        write_mosaic(
            tiles,
            bbox,
            destination,
            dtype="uint8",
            nodata=GSW_NODATA,
            workers=workers,
            progress=progress,
            force=force,
        )
        write_manifest_entry(
            f"jrc_gsw_{product}",
            source_url=GSW_SOURCE,
            retrieved_at=utc_now(),
            bbox=list(bbox),
            crs="EPSG:4326",
            license_=GSW_LICENSE,
            attribution=GSW_ATTRIBUTION,
            files=[destination],
        )
        written.append(destination)
    return written


def gsw_to_grid(path: Path | str, grid: Grid = GRID_CHIRPS) -> np.ndarray:
    """Ocurrencia maxima por celda de la rejilla (% de tiempo con agua)."""
    return raster_to_grid(path, grid, agg="max", nodata=float(GSW_NODATA))


def _aoi_grid(aoi: AOI) -> Grid:
    """La rejilla de trabajo del AOI (la resolucion de su region del catalogo)."""
    try:
        resolution = get_region(aoi.slug).grid_resolution
    except KeyError:
        resolution = GRID_CHIRPS.resolution
    return Grid(resolution=resolution, bbox=aoi.bbox)


def load_gsw_window(aoi: AOI, product: str = "occurrence", cache_dir: Path | str | None = None) -> list[Window]:
    """Ventana del GSW a resolucion nativa (30 m), un ``Window`` por tile.

    Las URLs de Planetary Computer requieren firma SAS; se firma en serie y
    solo lo que no esta en la cache. Los tiles del GSW son de 10 grados: un
    AOI grande puede caer en varios, y el mosaico nativo no se monta en RAM.
    """
    from mal_data_climate.data.window import read_stac_windows

    items = stac_items(GSW_COLLECTION, aoi.bbox, asset=product)
    if not items:
        raise RuntimeError(f"El STAC no devuelve tiles de {GSW_COLLECTION} para el bbox {aoi.bbox}")
    return read_stac_windows(items, aoi.bbox, product="gsw", crs=aoi.crs, cache_dir=cache_dir)


def load_gsw_grid(
    aoi: AOI,
    product: str = "occurrence",
    cache_dir: Path | str | None = None,
    *,
    provenance: dict[str, Any] | None = None,
) -> np.ndarray:
    """Ocurrencia maxima por celda de la rejilla, leyendo los COG por ventana.

    Agrega por tile e incrementalmente, sin materializar el mosaico nativo. El
    resultado coincide con `gsw_to_grid` sobre el mosaico local. ``provenance``
    (si se pasa) se rellena con los ``hrefs``, ventanas, bytes y cache.
    """
    grid = _aoi_grid(aoi)
    items = stac_items(GSW_COLLECTION, aoi.bbox, asset=product)
    if not items:
        raise RuntimeError(f"El STAC no devuelve tiles de {GSW_COLLECTION} para el bbox {aoi.bbox}")

    result = np.full((grid.n_rows, grid.n_cols), np.nan, dtype=np.float64)
    from mal_data_climate.data.window import read_stac_windows, record_provenance

    if provenance is not None:
        provenance.update({"hrefs": [], "window": [], "array_bytes": 0, "cache_hit": True})

    for window in read_stac_windows(items, aoi.bbox, product="gsw", crs=aoi.crs, cache_dir=cache_dir):
        values, count = window_to_grid(window.array, window.transform, grid, agg="max", nodata=float(GSW_NODATA))
        valid = count > 0
        result[valid] = np.fmax(result[valid], values[valid])
        if provenance is not None:
            record_provenance(provenance, window)
    return result
