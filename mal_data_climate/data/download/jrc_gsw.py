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
from typing import Callable, Sequence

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
    write_manifest_entry,
    write_mosaic,
)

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
