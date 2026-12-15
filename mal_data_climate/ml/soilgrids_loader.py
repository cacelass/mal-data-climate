"""SoilGrids (ISRIC) y GSW mensual para el AOI de Kumasi — HYDRO-001 ronda 2.

Descarga **real** (sin clave) de datos públicos para calibrar
``mal_data_climate.ml.hydrology``:

* **SoilGrids 2.0** vía los GeoTIFF/VRT de ``files.isric.org`` (lectura por
  ventana ``/vsicurl/`` sobre el VRT por capa, sin bajar el global): arcilla,
  limo, arena, carbono orgánico (soc) y densidad aparente (bdod) a 0–5 y
  5–15 cm, agregados por **media** a las celdas de ~5 km de la rejilla de
  Ghana (resolución 0,05°, la misma de la caché CHIRPS mensual
  ``data/raw/chirps/.cache/*.npy``, shape 140×100) que caen en el AOI de
  Kumasi bbox (-1,85, 6,5, -1,4, 6,85): 9×7 = 63 celdas.
* **JRC Global Surface Water, MonthlyHistory VER4-0** (la ruta FTP
  ``.../GSW/v1_4/`` devuelve 404; la real es
  ``.../GSWE/MonthlyHistory/VER4-0/tiles/<año>/<mes>/``): ventanas 2020 del
  tile 10W_10N, fracción de píxeles con agua por celda y mes. Las funciones
  puras de fracción/meses consecutivos viven en ``hydrology.py``; aquí sólo
  está la orquestación Kuasi → parquet.

La API REST puntual de SoilGrids (``rest.isric.org``) se probó y **no** se
usa: cada consulta tardó 45–51 s (``query_time_s`` del propio servicio) y
devolvió ``null`` en todas las capas; una consulta sin parámetros superó
70 s sin devolver fichero. Ver ``docs/references/07-hidrologia-datos.json``.

Las funciones de agregación/decodificación son puras (numpy) y testeables
offline; sólo ``fetch_*``/``download_*`` tocan la red (rasterio perezoso).
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

__all__ = [
    "GHANA_BBOX",
    "GRID_RESOLUTION_DEG",
    "GSW_PIXELS_PER_CELL",
    "KUMASI_BBOX",
    "SOILGRIDS_BASE_URL",
    "SOILGRIDS_DEPTHS_CM",
    "SOILGRIDS_NODATA",
    "SOILGRIDS_PROPERTIES",
    "KumasiCell",
    "aggregate_pixels_to_cells",
    "build_gsw_kumasi_monthly_table",
    "build_kumasi_soil_table",
    "convert_soilgrids_value",
    "decode_texture_fractions",
    "download_gsw_kumasi_monthly",
    "download_soilgrids_kumasi",
    "fetch_soilgrids_kumasi_cells",
    "kumasi_cells",
    "soilgrids_vrt_url",
]

#: AOI de referencia (entorno de Kumasi), WGS84 (oeste, sur, este, norte).
KUMASI_BBOX: tuple[float, float, float, float] = (-1.85, 6.5, -1.4, 6.85)

#: Bbox de la rejilla de trabajo de Ghana (origen de filas/columnas globales).
GHANA_BBOX: tuple[float, float, float, float] = (-3.5, 4.5, 1.5, 11.5)

#: Resolución de la rejilla CHIRPS/Ghana (0,05° ≈ 5,5 km a latitud de Kumasi).
GRID_RESOLUTION_DEG = 0.05

#: Base de los VRT por capa de SoilGrids 2.0 (acceso anónimo).
SOILGRIDS_BASE_URL = "https://files.isric.org/soilgrids/latest/data"

#: Propiedades SoilGrids usadas (las del lecho del charco: textura + C + densidad).
SOILGRIDS_PROPERTIES: tuple[str, ...] = ("clay", "silt", "sand", "soc", "bdod")

#: Profundidades del lecho (cm): 0–5 es la superficie; 5–15 el subsuelo inmediato.
SOILGRIDS_DEPTHS_CM: tuple[str, ...] = ("0-5cm", "5-15cm")

#: Nodata de los GeoTIFF de SoilGrids (int16).
SOILGRIDS_NODATA = -32768

#: Píxeles GSW (0,00025°) por celda de 0,05° en cada eje: 0,05/0,00025 = 200.
GSW_PIXELS_PER_CELL = 200

#: Factor de Van Bemmelen para pasar C orgánico a materia orgánica (SOM ≈ 1,724·SOC).
_SOC_TO_SOM_FACTOR = 1.724


@dataclass(frozen=True)
class KumasiCell:
    """Una celda de la rejilla de Ghana dentro del AOI de Kumasi.

    ``row``/``col`` son índices globales de la rejilla de Ghana (140×100):
    fila 0 = más al norte (centro 11,475°), columna 0 = más al oeste
    (centro −3,475°), igual que la caché CHIRPS mensual.
    """

    row: int
    col: int
    lat_center: float
    lon_center: float


def kumasi_cells(bbox: tuple[float, float, float, float] = KUMASI_BBOX) -> tuple[KumasiCell, ...]:
    """Celdas de la rejilla de Ghana (0,05°) cuyos centros caen en ``bbox``.

    Orden: fila norte→sur, columna oeste→este (el orden de la caché CHIRPS).
    Para el bbox de Kumasi son 63 celdas (filas 93–99, columnas 33–41).
    """
    west, south, east, north = bbox
    cells: list[KumasiCell] = []
    # Centros globales de la rejilla de Ghana (mismos que Grid en data/regions).
    for row in range(int(round((GHANA_BBOX[3] - GHANA_BBOX[1]) / GRID_RESOLUTION_DEG))):
        lat = GHANA_BBOX[3] - GRID_RESOLUTION_DEG * (row + 0.5)
        if not south <= lat <= north:
            continue
        for col in range(int(round((GHANA_BBOX[2] - GHANA_BBOX[0]) / GRID_RESOLUTION_DEG))):
            lon = GHANA_BBOX[0] + GRID_RESOLUTION_DEG * (col + 0.5)
            if west <= lon <= east:
                cells.append(KumasiCell(row=row, col=col, lat_center=float(lat), lon_center=float(lon)))
    return tuple(cells)


def soilgrids_vrt_url(prop: str, depth_cm: str, stat: str = "mean") -> str:
    """URL del VRT mosaico de una capa SoilGrids (p. ej. ``clay_0-5cm_mean.vrt``)."""
    if prop not in SOILGRIDS_PROPERTIES:
        raise ValueError(f"propiedad SoilGrids no soportada: {prop!r} (válidas: {', '.join(SOILGRIDS_PROPERTIES)})")
    if depth_cm not in SOILGRIDS_DEPTHS_CM:
        raise ValueError(f"profundidad no soportada: {depth_cm!r} (válidas: {', '.join(SOILGRIDS_DEPTHS_CM)})")
    if stat != "mean":
        raise ValueError(f"estadístico no soportado: {stat!r} (sólo 'mean' en v1)")
    return f"{SOILGRIDS_BASE_URL}/{prop}/{prop}_{depth_cm}_{stat}.vrt"


def convert_soilgrids_value(prop: str, raw_mean: float) -> float:
    """Convierte la media cruda del GeoTIFF a unidad física documentada.

    Unidades crudas de los GeoTIFF SoilGrids 2.0 (verificadas contra la REST
    en el punto de Kumasi y por suma de texturas ≈ 1000 g/kg):

    * clay/silt/sand: g/kg → fracción (``raw/1000``).
    * soc: dg/kg → g/kg (``raw/10``; 1 dg/kg = 0,1 g/kg).
    * bdod: cg/cm³ → kg/m³ (``raw*10``; 1 cg/cm³ = 10 kg/m³).

    ``NaN`` de entrada se propaga (celda sin píxeles válidos).
    """
    if prop in ("clay", "silt", "sand"):
        return float(raw_mean) / 1000.0
    if prop == "soc":
        return float(raw_mean) / 10.0
    if prop == "bdod":
        return float(raw_mean) * 10.0
    raise ValueError(f"propiedad SoilGrids desconocida: {prop!r}")


def decode_texture_fractions(clay_gkg: float, silt_gkg: float, sand_gkg: float) -> tuple[float, float, float]:
    """Fracciones (arcilla, limo, arena) desde g/kg SoilGrids, con control de suma.

    Las tres fracciones de la tierra fina deben sumar ≈1000 g/kg; se acepta
    [850, 1150] g/kg (redondeos/medias por celda) y se devuelve cada una
    dividida por 1000 sin renormalizar — la suma ≈1 queda visible en el
    parquet en vez de ocultarla forzando el cierre.
    """
    total = clay_gkg + silt_gkg + sand_gkg
    if not 850.0 <= total <= 1150.0:
        raise ValueError(f"suma de texturas fuera de [850, 1150] g/kg: {total:g} (clay={clay_gkg:g}, silt={silt_gkg:g}, sand={sand_gkg:g})")
    return clay_gkg / 1000.0, silt_gkg / 1000.0, sand_gkg / 1000.0


def aggregate_pixels_to_cells(
    values: np.ndarray,
    pixel_lats: np.ndarray,
    pixel_lons: np.ndarray,
    cells: Sequence[KumasiCell],
    nodata: float = SOILGRIDS_NODATA,
) -> tuple[np.ndarray, np.ndarray]:
    """Media por celda de la rejilla de Ghana desde píxeles (cualquier proyección).

    Cada píxel se asigna a su celda global ``(floor((11,5−lat)/0,05),
    floor((lon+3,5)/0,05))`` y se promedia dentro de las ``cells`` pedidas.
    Devuelve ``(medias, conteos)`` alineados con ``cells``; media ``NaN``
    donde no hay píxeles válidos. Píxeles con ``values == nodata`` o lat/lon
    no finitos se ignoran.
    """
    vals = np.asarray(values, dtype=float)
    lats = np.asarray(pixel_lats, dtype=float)
    lons = np.asarray(pixel_lons, dtype=float)
    if vals.shape != lats.shape or vals.shape != lons.shape:
        raise ValueError(f"shape mismatch valor/lat/lon: {vals.shape} / {lats.shape} / {lons.shape}")
    valid = (vals != float(nodata)) & np.isfinite(vals) & np.isfinite(lats) & np.isfinite(lons)
    rows = np.floor((GHANA_BBOX[3] - lats) / GRID_RESOLUTION_DEG).astype(int)
    cols = np.floor((lons - GHANA_BBOX[0]) / GRID_RESOLUTION_DEG).astype(int)
    means = np.full(len(cells), np.nan, dtype=float)
    counts = np.zeros(len(cells), dtype=int)
    for idx, cell in enumerate(cells):
        mask = valid & (rows == cell.row) & (cols == cell.col)
        counts[idx] = int(np.count_nonzero(mask))
        if counts[idx] > 0:
            means[idx] = float(np.mean(vals[mask]))
    return means, counts


def _fetch_vrt_window(prop: str, depth_cm: str, bbox: tuple[float, float, float, float]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Ventana SoilGrids + lat/lon WGS84 por píxel (red; rasterio perezoso).

    El VRT vive en Interrupted Goode Homolosine (metros, 250 m): se lee la
    ventana nativa del bbox transformado y se proyectan los centros de
    píxel a EPSG:4326 para agregarlos a la rejilla de Ghana.
    """
    import rasterio  # import perezoso: los tests offline no necesitan el extra geo
    from rasterio.warp import transform as warp_transform
    from rasterio.warp import transform_bounds
    from rasterio.windows import from_bounds

    url = "/vsicurl/" + soilgrids_vrt_url(prop, depth_cm)
    with rasterio.open(url) as src:
        projected = transform_bounds("EPSG:4326", src.crs, *bbox, densify_pts=21)
        window = from_bounds(*projected, src.transform)
        data = src.read(1, window=window)
        height, width = int(window.height), int(window.width)
        if data.shape != (height, width):
            height, width = data.shape
        col_off, row_off = float(window.col_off), float(window.row_off)
        # Centros de píxel en la proyección nativa (transform es axis-aligned).
        xs_1d = src.transform.a * (col_off + np.arange(width, dtype=float) + 0.5) + src.transform.c
        ys_1d = src.transform.e * (row_off + np.arange(height, dtype=float) + 0.5) + src.transform.f
        grid_x, grid_y = np.meshgrid(xs_1d, ys_1d)
        lons_flat, lats_flat = warp_transform(src.crs, "EPSG:4326", grid_x.ravel().tolist(), grid_y.ravel().tolist())
    return data, np.asarray(lats_flat, dtype=float).reshape(data.shape), np.asarray(lons_flat, dtype=float).reshape(data.shape)


def fetch_soilgrids_kumasi_cells(
    bbox: tuple[float, float, float, float] = KUMASI_BBOX,
    properties: Sequence[str] = SOILGRIDS_PROPERTIES,
    depths_cm: Sequence[str] = SOILGRIDS_DEPTHS_CM,
) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
    """Medias crudas SoilGrids por celda de Kumasi (red): ``{capa: (medias, conteos)}``.

    Clave de capa: ``"{prop}_{depth}"`` (p. ej. ``"clay_0-5cm"``), valores en
    las unidades crudas del GeoTIFF (ver ``convert_soilgrids_value``).
    """
    cells = kumasi_cells(bbox)
    means: dict[str, np.ndarray] = {}
    counts: dict[str, np.ndarray] = {}
    for prop in properties:
        for depth_cm in depths_cm:
            data, lats, lons = _fetch_vrt_window(prop, depth_cm, bbox)
            layer_means, layer_counts = aggregate_pixels_to_cells(data, lats, lons, cells)
            means[f"{prop}_{depth_cm}"] = layer_means
            counts[f"{prop}_{depth_cm}"] = layer_counts
    return means, counts


def build_kumasi_soil_table(
    raw_means: Mapping[str, Sequence[float] | np.ndarray],
    raw_counts: Mapping[str, Sequence[int] | np.ndarray] | None = None,
) -> pd.DataFrame:
    """Tabla por celda: fracciones/unidades físicas + textura/Ks/CN derivados.

    Entrada: medias crudas por capa ``"{prop}_{depth}"`` alineadas con
    ``kumasi_cells()``. Salida: una fila por celda con, por profundidad,
    ``clay_frac_*``, ``silt_frac_*``, ``sand_frac_*``, ``soc_gkg_*``,
    ``bdod_kgm3_*`` y, para 0–5 cm, ``texture_0_5cm``, ``ks_mm_day_0_5cm``
    (pedotransferencia de ``hydrology.SoilParameters``), ``cn_0_5cm`` y
    ``som_frac_0_5cm`` (SOC×1,724, sólo metadato: en v1 no entra en la Ks).
    """
    from mal_data_climate.ml.hydrology import SoilParameters

    cells = kumasi_cells()
    n = len(cells)
    for layer, values in raw_means.items():
        if len(values) != n:
            raise ValueError(f"capa {layer!r} con {len(values)} valores; se esperaban {n} celdas")
    rows: list[dict[str, Any]] = []
    for idx, cell in enumerate(cells):
        row: dict[str, Any] = {"row": cell.row, "col": cell.col, "lat_center": cell.lat_center, "lon_center": cell.lon_center}
        for depth_cm in SOILGRIDS_DEPTHS_CM:
            suffix = depth_cm.replace("-", "_").replace("cm", "cm")
            clay_gkg = float(raw_means[f"clay_{depth_cm}"][idx])
            silt_gkg = float(raw_means[f"silt_{depth_cm}"][idx])
            sand_gkg = float(raw_means[f"sand_{depth_cm}"][idx])
            if np.isfinite(clay_gkg) and np.isfinite(silt_gkg) and np.isfinite(sand_gkg):
                clay_frac, silt_frac, sand_frac = decode_texture_fractions(clay_gkg, silt_gkg, sand_gkg)
            else:
                clay_frac = silt_frac = sand_frac = float("nan")
            row[f"clay_frac_{suffix}"] = clay_frac
            row[f"silt_frac_{suffix}"] = silt_frac
            row[f"sand_frac_{suffix}"] = sand_frac
            row[f"soc_gkg_{suffix}"] = convert_soilgrids_value("soc", float(raw_means[f"soc_{depth_cm}"][idx]))
            row[f"bdod_kgm3_{suffix}"] = convert_soilgrids_value("bdod", float(raw_means[f"bdod_{depth_cm}"][idx]))
            if depth_cm == "0-5cm":
                row["n_valid_0_5cm"] = int(raw_counts[f"clay_{depth_cm}"][idx]) if raw_counts is not None else None
                if np.isfinite(clay_frac) and np.isfinite(sand_frac):
                    soc_frac = row[f"soc_gkg_{suffix}"] / 1000.0
                    soil = SoilParameters.from_fractions(
                        sand_frac=float(sand_frac),
                        clay_frac=float(clay_frac),
                        organic_matter_frac=float(soc_frac * _SOC_TO_SOM_FACTOR) if np.isfinite(soc_frac) else None,
                    )
                    row["texture_0_5cm"] = soil.resolved_texture()
                    row["ks_mm_day_0_5cm"] = soil.effective_ks_mm_day()
                    row["cn_0_5cm"] = soil.effective_cn()
                    row["som_frac_0_5cm"] = float(soc_frac * _SOC_TO_SOM_FACTOR) if np.isfinite(soc_frac) else float("nan")
                else:
                    row["texture_0_5cm"] = None
                    row["ks_mm_day_0_5cm"] = float("nan")
                    row["cn_0_5cm"] = float("nan")
                    row["som_frac_0_5cm"] = float("nan")
        rows.append(row)
    return pd.DataFrame(rows)


def build_gsw_kumasi_monthly_table(monthly_fractions: np.ndarray) -> pd.DataFrame:
    """Fracciones mensuales GSW (mes, fila_celda, col_celda) → tabla por celda.

    Entrada: array ``(meses, filas_celda, cols_celda)`` de
    ``hydrology.monthly_cell_water_fractions``. Columnas
    ``frac_2020_01``…``frac_2020_12`` (el sufijo es el mes 01–12 del año
    descargado; el año va en la procedencia, no en el nombre de columna).
    """
    fracs = np.asarray(monthly_fractions, dtype=float)
    if fracs.ndim != 3:
        raise ValueError(f"se esperaba (meses, filas, cols); recibido shape {fracs.shape}")
    cells = kumasi_cells()
    n_months, n_rows, n_cols = fracs.shape
    if (n_rows, n_cols) != (7, 9):
        raise ValueError(f"forma de celdas inesperada {(n_rows, n_cols)}; para el AOI de Kumasi se espera (7, 9)")
    rows: list[dict[str, Any]] = []
    for idx, cell in enumerate(cells):
        r_local, c_local = divmod(idx, n_cols)
        row: dict[str, Any] = {"row": cell.row, "col": cell.col, "lat_center": cell.lat_center, "lon_center": cell.lon_center}
        for month in range(n_months):
            row[f"frac_m{month + 1:02d}"] = float(fracs[month, r_local, c_local])
        rows.append(row)
    return pd.DataFrame(rows)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_soilgrids_kumasi(out_path: Path | str = "data/processed/soilgrids_kumasi.parquet") -> dict[str, Any]:
    """Descarga SoilGrids de Kumasi, agrega a la rejilla de Ghana y escribe parquet.

    Devuelve la procedencia (URLs, fecha UTC, filas, bytes y sha256 del
    parquet) para volcarla en ``docs/references/07-hidrologia-datos.json``.
    """
    means, counts = fetch_soilgrids_kumasi_cells()
    table = build_kumasi_soil_table(means, counts)
    destination = Path(out_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    table.to_parquet(destination, index=False)
    return {
        "source_url": SOILGRIDS_BASE_URL,
        "vrt_urls": [soilgrids_vrt_url(prop, depth) for prop in SOILGRIDS_PROPERTIES for depth in SOILGRIDS_DEPTHS_CM],
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "bbox_wgs84": list(KUMASI_BBOX),
        "grid": {"origin_bbox": list(GHANA_BBOX), "resolution_deg": GRID_RESOLUTION_DEG, "n_rows": int(table.shape[0])},
        "properties": list(SOILGRIDS_PROPERTIES),
        "depths_cm": list(SOILGRIDS_DEPTHS_CM),
        "file": str(destination),
        "bytes": int(destination.stat().st_size),
        "sha256": _sha256_file(destination),
        "n_cells": int(table.shape[0]),
    }


def download_gsw_kumasi_monthly(year: int = 2020, out_path: Path | str = "data/processed/gsw_kumasi_2020_monthly_fractions.parquet") -> dict[str, Any]:
    """Descarga MonthlyHistory GSW del año, fracciones por celda y escribe parquet.

    Las ventanas mensuales se leen del tile 10W_10N en el servidor FTP de
    JRC (``jeodpp.jrc.ec.europa.eu/.../GSWE/MonthlyHistory/VER4-0/...``) con
    lectura por ventana; la fracción de agua por celda/mes se calcula con
    ``hydrology.monthly_cell_water_fractions`` (valor 2 = agua).
    """
    from mal_data_climate.ml.hydrology import fetch_gsw_monthly_windows, gsw_monthly_tile_url, monthly_cell_water_fractions

    monthly = fetch_gsw_monthly_windows(year, KUMASI_BBOX)
    fractions = monthly_cell_water_fractions(monthly, GSW_PIXELS_PER_CELL)
    table = build_gsw_kumasi_monthly_table(fractions)
    destination = Path(out_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    table.to_parquet(destination, index=False)
    return {
        "source_url": "https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GSWE/MonthlyHistory/VER4-0/tiles",
        "tile_urls": [gsw_monthly_tile_url(year, month) for month in range(1, 13)],
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "bbox_wgs84": list(KUMASI_BBOX),
        "year": int(year),
        "water_value": 2,
        "pixels_per_cell": GSW_PIXELS_PER_CELL,
        "file": str(destination),
        "bytes": int(destination.stat().st_size),
        "sha256": _sha256_file(destination),
        "n_cells": int(table.shape[0]),
    }
