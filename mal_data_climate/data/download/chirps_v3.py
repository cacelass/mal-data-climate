"""CHIRPS v3.0 (CHC/UCSB, Funk et al. 2026): loader mensual por ventana.

CHIRPS v3 (DOI del paper 10.1038/s41597-026-07096-4; datos DOI
10.15780/G2JQ0P) corrige la subcaptacion de v2.0 (media global mensual
77,6 frente a 70,9 mm/mes en el paper) y sustituye a la produccion v2,
que termina tras 2026-12. Este loader es **nuevo y separado**: no toca
``chirps.py`` (v2.0) ni mezcla versiones en una misma serie.

Rutas verificadas con HEAD el 2026-12-15 (la sonda previa a
``chirps-v3.0.2024.01.cog`` en ``monthly/global/cogs/`` habia dado 404;
repetida en esta sesion devuelve 200):

- COG global mensual (VENTAJA: lectura por ventana con rasterio, sin
  bajar el fichero entero ~29 MiB/mes)::

      https://data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/global/cogs/chirps-v3.0.YYYY.MM.cog

  Verificado abriendo el COG 2024.01/2024.07/1982.01: 7200x2400 px,
  float32, 0.05 grados, origen lon -180 / lat 60, CRS EPSG:4326, sin
  tag nodata (el centinela es -9999, como en v2). La ventana de Ghana
  ``[-3.5, 4.5, 1.5, 11.5]`` sale 140x100, pixel a pixel alineada con la
  cache v2 (``data/raw/chirps/.cache``): mismo ``bbox_window``, mismo
  desplazamiento de una fila (el origen del producto esta en un borde
  de pixel y ``bbox_window`` redondea hacia abajo).
- GeoTIFF Africa mensual (alternativa, ~4,9 MiB/mes, sin carpeta COG)::

      https://data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/africa/tifs/chirps-v3.0.YYYY.MM.tif

  1500x1600 px, origen lon -20 / lat 40; la ventana de Ghana coincide
  valor a valor con la del COG global (verificado 2024.01). Como no es
  COG, la descarga es del fichero completo, secuencial y con pausa de
  cortesia (fair-use del CHC); el tif se borra tras recortar Ghana.

Unidades: el COG **mensual** guarda la **acumulacion del mes en mm**
(total mensual, igual que v2; para mm/dia dividir por los dias del
mes). Verificado por magnitud: la media de Ghana en 2024-07 es
~118 mm (mes humedo) y en 2024-01 ~10 mm (mes seco), incompatibles con
una tasa diaria.

Materializacion: un ``.npy`` float32 por mes en
``data/raw/chirps_v3/chirps_v3_monthly_YYYY_MM.npy`` (140x100 con NaN
donde el centinela es -9999: el mar al sur de la costa), mas
``manifest_v3.json`` en el mismo directorio con sha256 por fichero.
La agregacion por bandas de latitud reutiliza
``evaluation.real_data`` (``LAT_BANDS``/``biome_monthly_means``/
``grid_latitudes``, las mismas bandas coastal/forest/savanna de
VAL-003) para que la comparacion v2-v3 y la re-ejecucion del
incumbente sean homogeneas con lo ya publicado.

CLI::

    python -m mal_data_climate.data.download.chirps_v3 --demo            # offline, sintetico etiquetado
    python -m mal_data_climate.data.download.chirps_v3 --materialize     # baja 1982-2024 por ventana COG
    python -m mal_data_climate.data.download.chirps_v3 --compare --incumbent
"""

from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Callable, Sequence

import numpy as np
import pandas as pd
import rasterio
import requests
from rasterio.errors import RasterioIOError

from mal_data_climate.data.budget import replace_file
from mal_data_climate.data.download.base import BBox, bbox_window, download_file, retry_call, sha256_file, utc_now
from mal_data_climate.utils import paths

CHIRPS_V3_SOURCE = "https://data.chc.ucsb.edu/products/CHIRPS/v3.0/"
CHIRPS_V3_VERSION = "CHIRPS v3.0"
CHIRPS_V3_LICENSE = "CC-BY-4.0"
CHIRPS_V3_ATTRIBUTION = "CHIRPS v3.0 — Climate Hazards Center, UC Santa Barbara (Funk et al. 2026, Sci Data 13:718)"
CHIRPS_V3_DOI = "10.1038/s41597-026-07096-4"
CHIRPS_V3_DATA_DOI = "10.15780/G2JQ0P"

#: COG global mensual (lectura por ventana; verificado HTTP 200 el 2026-12-15).
CHIRPS_V3_COG_MONTHLY_URL = "https://data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/global/cogs/chirps-v3.0.{year:04d}.{month:02d}.cog"

#: GeoTIFF de Africa mensual (descarga completa secuencial; HTTP 200 verificado).
CHIRPS_V3_AFRICA_TIF_MONTHLY_URL = "https://data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/africa/tifs/chirps-v3.0.{year:04d}.{month:02d}.tif"

#: Productos soportados por la materializacion.
PRODUCT_COG_GLOBAL = "cog_global"
PRODUCT_TIF_AFRICA = "tif_africa"
PRODUCTS = (PRODUCT_COG_GLOBAL, PRODUCT_TIF_AFRICA)

#: Bbox de Ghana del catalogo (la misma que la cache v2 de VAL-003).
GHANA_BBOX: BBox = (-3.5, 4.5, 1.5, 11.5)

#: Los ficheros CHIRPS v3 no llevan tag nodata: el valor -9999 lo es (como en v2).
CHIRPS_V3_NODATA = -9999.0

#: Unidades del mensual: acumulacion del mes en mm (no mm/dia).
CHIRPS_V3_MONTHLY_UNITS = "mm"

#: Rango por defecto de la materializacion (el que entrega el producto verificado).
DEFAULT_START_YEAR = 1982
DEFAULT_END_YEAR = 2024

#: Intentos de cada lectura remota (el servidor del CHC se cae de vez en cuando).
READ_ATTEMPTS = 3
READ_BASE_DELAY = 1.0

#: Pausa de cortesia entre descargas completas del tif de Africa (fair-use CHC: ~1 peticion/s).
AFRICA_TIF_PAUSE_SECONDS = 1.0

#: Nombre del manifiesto de procedencia dentro del propio directorio de datos.
MANIFEST_FILENAME = "manifest_v3.json"


def default_data_dir() -> Path:
    """Directorio por defecto de la serie v3: ``data/raw/chirps_v3`` (fuera de git)."""
    return Path(paths.RAW_DATA_DIR) / "chirps_v3"


def chirps_v3_cog_url(year: int, month: int) -> str:
    """URL del COG global mensual de CHIRPS v3 para un mes."""
    return CHIRPS_V3_COG_MONTHLY_URL.format(year=int(year), month=int(month))


def chirps_v3_africa_tif_url(year: int, month: int) -> str:
    """URL del GeoTIFF de Africa mensual de CHIRPS v3 para un mes."""
    return CHIRPS_V3_AFRICA_TIF_MONTHLY_URL.format(year=int(year), month=int(month))


def month_filename(year: int, month: int) -> str:
    """Nombre del ``.npy`` materializado de un mes."""
    return f"chirps_v3_monthly_{int(year):04d}_{int(month):02d}.npy"


def month_path(directory: Path | str, year: int, month: int) -> Path:
    """Ruta del ``.npy`` de un mes en el directorio de la serie v3."""
    return Path(directory) / month_filename(year, month)


def _mask_nodata(values: np.ndarray, nodata: float | None) -> np.ndarray:
    """Pasa el centinela -9999 (y el nodata declarado, si lo hay) a NaN."""
    array = np.asarray(values, dtype="float32").copy()
    array[array == CHIRPS_V3_NODATA] = np.nan
    if nodata is not None and np.isfinite(nodata):
        array[array == float(nodata)] = np.nan
    return array


def read_window(source: str | Path, bbox: BBox) -> np.ndarray:
    """Lee solo la ventana del bbox de un raster CHIRPS v3 (local o URL COG).

    Devuelve float32 (n_rows, n_cols) con NaN donde no hay dato. Con una
    URL COG, GDAL hace range requests: no se descarga el fichero global
    entero. Sin reintentos (lo pone quien llama, :func:`read_chirps_v3_month`).
    """
    with rasterio.open(source) as dataset:
        window = bbox_window(dataset.transform, bbox)
        data = dataset.read(1, window=window)
        nodata = dataset.nodata
    return _mask_nodata(np.asarray(data), nodata)


def window_centres(source: str | Path, bbox: BBox) -> tuple[np.ndarray, np.ndarray]:
    """Centros de celda (lat descendente, lon ascendente) de la ventana leida.

    Usan el transform real del producto (no la formula desde el bbox):
    para Ghana en el COG global la primera fila centrada es ~11.525 y la
    ultima ~4.575, porque ``bbox_window`` desplaza la ventana una fila
    al norte respecto al borde exacto del bbox (el mismo desplazamiento
    que tiene la cache v2, con la que la ventana queda pixel a pixel
    alineada). La agregacion por bandas de VAL-003 etiqueta las filas
    con ``evaluation.real_data.grid_latitudes`` (11.475..4.525); este
    modulo conserva esa etiqueta en la comparacion para ser homogeneo
    con lo publicado y documenta el desplazamiento aqui y en el doc 26.
    """
    with rasterio.open(source) as dataset:
        window = bbox_window(dataset.transform, bbox)
        transform = dataset.window_transform(window)
        n_rows, n_cols = int(window.height), int(window.width)
    lon = transform.c + (np.arange(n_cols, dtype=np.float64) + 0.5) * float(transform.a)
    lat = transform.f + (np.arange(n_rows, dtype=np.float64) + 0.5) * float(transform.e)
    return lat.astype(np.float64), lon.astype(np.float64)


def _read_month_cog(year: int, month: int, bbox: BBox) -> np.ndarray:
    """Una lectura por ventana del COG global (sin reintentos)."""
    return read_window(chirps_v3_cog_url(year, month), bbox)


def read_chirps_v3_month_cog(year: int, month: int, bbox: BBox = GHANA_BBOX) -> np.ndarray:
    """Precipitacion de un mes leida por ventana del COG global v3, con reintentos."""
    return retry_call(
        lambda: _read_month_cog(int(year), int(month), bbox),
        attempts=READ_ATTEMPTS,
        base_delay=READ_BASE_DELAY,
        exceptions=(RasterioIOError, requests.RequestException),
    )


def _save_month(directory: Path, year: int, month: int, values: np.ndarray, *, force: bool = False) -> Path:
    """Guarda un mes como ``.npy`` float32 (escritura atomica via ``.part``)."""
    directory.mkdir(parents=True, exist_ok=True)
    destination = month_path(directory, year, month)
    partial = destination.with_name(destination.name + ".part")
    with open(partial, "wb") as handle:
        np.save(handle, np.asarray(values, dtype="float32"))
    return replace_file(partial, destination, force=force)


def _fetch_and_save_cog(year: int, month: int, bbox: BBox, directory: Path, *, force: bool = False) -> Path:
    """Lee un mes del COG por ventana y lo deja materializado."""
    values = read_chirps_v3_month_cog(year, month, bbox)
    return _save_month(directory, year, month, values, force=force)


def _fetch_and_save_africa_tif(
    year: int,
    month: int,
    bbox: BBox,
    directory: Path,
    *,
    tif_cache_dir: Path,
    force: bool = False,
) -> Path:
    """Baja el tif de Africa de un mes, recorta Ghana y borra el tif completo.

    Descarga secuencial pensada para llamarse de uno en uno (con la pausa
    de cortesia en :func:`materialize_chirps_v3`): el fichero de ~5 MiB no
    se conserva, solo el ``.npy`` de Ghana (~56 KB).
    """
    tif_cache_dir.mkdir(parents=True, exist_ok=True)
    tif_path = tif_cache_dir / f"chirps-v3.0.{int(year):04d}.{int(month):02d}.tif"
    try:
        download_file(chirps_v3_africa_tif_url(year, month), tif_path, force=force, timeout=120, retries=READ_ATTEMPTS)
        values = read_window(tif_path, bbox)
    finally:
        tif_path.unlink(missing_ok=True)
    return _save_month(directory, year, month, values, force=force)


def _periods(years: Sequence[int], months: Sequence[int]) -> list[tuple[int, int]]:
    """Meses pedidos (año, mes), validados y sin duplicados."""
    selected_months = [int(month) for month in months]
    if not selected_months or any(month < 1 or month > 12 for month in selected_months):
        raise ValueError(f"meses fuera de rango [1, 12]: {selected_months}")
    periods = [(int(year), month) for year in years for month in selected_months]
    if not periods:
        raise ValueError("no hay meses que materializar")
    return periods


def list_local_months(directory: Path | str) -> list[tuple[int, int, Path]]:
    """Meses ``.npy`` presentes en el directorio, ordenados: [(año, mes, ruta)]."""
    found: list[tuple[int, int, Path]] = []
    for path in sorted(Path(directory).glob("chirps_v3_monthly_*.npy")):
        parts = path.stem.split("_")
        try:
            year, month = int(parts[-2]), int(parts[-1])
        except (IndexError, ValueError):
            continue
        found.append((year, month, path))
    return found


def build_manifest(
    directory: Path | str,
    *,
    bbox: BBox = GHANA_BBOX,
    product: str = PRODUCT_COG_GLOBAL,
    requested: Sequence[tuple[int, int]] = (),
    gaps: Sequence[tuple[int, int]] = (),
    grid_shape: tuple[int, int] | None = None,
    http_status: dict[str, object] | None = None,
) -> dict[str, object]:
    """Manifiesto de procedencia de lo materializado (sha256 por fichero).

    Se (re)construye desde los ``.npy`` presentes en el directorio: no
    necesita red y se puede regenerar sin redescargar nada.
    """
    target_dir = Path(directory)
    files: list[dict[str, object]] = []
    present_set: set[tuple[int, int]] = set()
    total_bytes = 0
    shape_seen: tuple[int, int] | None = grid_shape
    for year, month, path in list_local_months(target_dir):
        present_set.add((int(year), int(month)))
        size = int(path.stat().st_size)
        total_bytes += size
        entry: dict[str, object] = {
            "file": path.name,
            "year": int(year),
            "month": int(month),
            "path": str(path),
            "sha256": sha256_file(path),
            "bytes": size,
        }
        files.append(entry)
        if shape_seen is None:
            array = np.load(path)
            shape_seen = (int(array.shape[0]), int(array.shape[1]))
    requested_set = {(int(y), int(m)) for y, m in requested}
    gap_set = (requested_set - present_set) if requested_set else set()
    gap_set |= {(int(y), int(m)) for y, m in gaps}
    manifest_gaps = [f"{y:04d}-{m:02d}" for y, m in sorted(gap_set)]
    url_template = CHIRPS_V3_COG_MONTHLY_URL if product == PRODUCT_COG_GLOBAL else CHIRPS_V3_AFRICA_TIF_MONTHLY_URL
    manifest: dict[str, object] = {
        "dataset": "chirps_v3_monthly_ghana",
        "version": CHIRPS_V3_VERSION,
        "product": product,
        "source_url": CHIRPS_V3_SOURCE,
        "url_template": url_template,
        "paper_doi": CHIRPS_V3_DOI,
        "data_doi": CHIRPS_V3_DATA_DOI,
        "license": CHIRPS_V3_LICENSE,
        "attribution": CHIRPS_V3_ATTRIBUTION,
        "units": CHIRPS_V3_MONTHLY_UNITS,
        "units_note": "acumulacion mensual en mm (el total del mes, no mm/dia); nodata -9999 en origen -> NaN en los .npy",
        "bbox": [float(value) for value in bbox],
        "grid_shape_rows_cols": [int(shape_seen[0]), int(shape_seen[1])] if shape_seen is not None else None,
        "resolution_deg": 0.05,
        "retrieved_at": utc_now(),
        "read_mode": "ventana COG (range requests, sin descargar el global entero)"
        if product == PRODUCT_COG_GLOBAL
        else "descarga secuencial del tif de Africa con pausa de cortesia; el tif completo no se conserva",
        "window_note": (
            "ventana 140x100 pixel a pixel alineada con la cache v2 (mismo bbox_window); los centros "
            "reales del transform son ~0.05 grados mayores que la etiqueta grid_latitudes de VAL-003 (ver doc 26)"
        ),
        "n_requested": int(len(requested_set)) if requested_set else None,
        "n_files": int(len(files)),
        "total_bytes": int(total_bytes),
        "gaps": manifest_gaps,
        "http_status": dict(http_status or {}),
        "files": files,
    }
    return manifest


def write_manifest(directory: Path | str, manifest: dict[str, object]) -> Path:
    """Escribe ``manifest_v3.json`` en el directorio de datos (atomico via ``.part``)."""
    target_dir = Path(directory)
    target_dir.mkdir(parents=True, exist_ok=True)
    destination = target_dir / MANIFEST_FILENAME
    partial = destination.with_name(destination.name + ".part")
    partial.write_text(json.dumps(manifest, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    replace_file(partial, destination, force=True)
    return destination


def materialize_chirps_v3(
    years: Sequence[int],
    *,
    months: Sequence[int] = tuple(range(1, 13)),
    out_dir: Path | str | None = None,
    bbox: BBox = GHANA_BBOX,
    product: str = PRODUCT_COG_GLOBAL,
    workers: int = 4,
    pause_seconds: float = 0.0,
    force: bool = False,
    progress: Callable[[str], None] | None = print,
) -> Path:
    """Materializa la serie mensual de Ghana: un ``.npy`` por mes + manifiesto.

    Con ``product="cog_global"`` (defecto) cada mes se lee por ventana
    del COG global (range requests; ``workers`` en paralelo, 4 por
    defecto como en v2: el CHC se cuelga con mas). Con
    ``product="tif_africa"`` la descarga es secuencial (``workers``
    debe ser 1), con ``pause_seconds`` de cortesia entre peticiones
    (1.0 por defecto en la CLI para ese producto) y el tif completo se
    borra tras el recorte. Reanudable: los meses ya presentes se
    conservan salvo ``force``. Un mes que agota los reintentos queda
    como hueco declarado en el manifiesto, no como error silencioso.
    """
    if product not in PRODUCTS:
        raise ValueError(f"producto no soportado: {product!r} (válidos: {list(PRODUCTS)})")
    if product == PRODUCT_TIF_AFRICA and int(workers) > 1:
        raise ValueError("el tif de Africa se descarga en serie (fair-use del CHC): usa workers=1 y pause_seconds>=1.0")
    periods = _periods(years, months)
    directory = Path(out_dir) if out_dir is not None else default_data_dir()
    directory.mkdir(parents=True, exist_ok=True)

    gaps: list[tuple[int, int]] = []
    pending: list[tuple[int, int]] = []
    for year, month in periods:
        if not force and month_path(directory, year, month).exists():
            continue
        pending.append((year, month))
    if progress:
        progress(f"  CHIRPS v3 ({product}): {len(periods)} meses pedidos, {len(pending)} por descargar, {len(periods) - len(pending)} ya en disco")

    if pending and product == PRODUCT_TIF_AFRICA:
        tif_cache = directory / ".tif_cache"
        for index, (year, month) in enumerate(pending):
            try:
                _fetch_and_save_africa_tif(year, month, bbox, directory, tif_cache_dir=tif_cache, force=force)
            except Exception:  # noqa: BLE001 — el hueco queda declarado en el manifiesto
                gaps.append((year, month))
            if progress and (index + 1) % 12 == 0:
                progress(f"    {index + 1}/{len(pending)} meses (pending)")
            if pause_seconds > 0 and index + 1 < len(pending):
                time.sleep(float(pause_seconds))
    elif pending:

        def _job(year: int, month: int) -> tuple[int, int, str | None]:
            try:
                _fetch_and_save_cog(year, month, bbox, directory, force=force)
                return year, month, None
            except Exception as error:  # noqa: BLE001 — el hueco queda declarado en el manifiesto
                return year, month, f"{type(error).__name__}: {error}"

        done = 0
        with ThreadPoolExecutor(max_workers=max(1, int(workers))) as executor:
            futures = {executor.submit(_job, year, month): (year, month) for year, month in pending}
            for future in as_completed(futures):
                year, month, error = future.result()
                done += 1
                if error is not None:
                    gaps.append((year, month))
                if progress and done % 12 == 0:
                    progress(f"    {done}/{len(pending)} meses (pending)")

    manifest = build_manifest(directory, bbox=bbox, product=product, requested=periods, gaps=gaps)
    manifest_path = write_manifest(directory, manifest)
    if progress:
        progress(f"  CHIRPS v3 materializado en {directory}: {manifest['n_files']} ficheros, {manifest['total_bytes']} bytes, huecos={manifest['gaps']}")
    return manifest_path


def load_local_series(
    directory: Path | str,
    *,
    start: str = "1982-01-01",
    end: str = "2024-12-01",
) -> tuple[pd.DatetimeIndex, dict[str, np.ndarray], np.ndarray, tuple[str, ...]]:
    """Serie mensual por banda desde los ``.npy`` locales (estilo VAL-003).

    Agrega cada mes con ``evaluation.real_data.biome_monthly_means`` sobre
    las latitudes de ``grid_latitudes`` (mismas bandas y misma etiqueta de
    rejilla que VAL-003). Los meses sin fichero quedan NaN (sin rellenar:
    quien puntua decide LOCF o descarte, como en ``real_data``) y se
    devuelven listados. Devuelve ``(fechas, precip_por_banda, latitudes,
    meses_ausentes)``.
    """
    from mal_data_climate.evaluation.real_data import LAT_BANDS, biome_monthly_means, grid_latitudes

    target_dir = Path(directory)
    if not target_dir.is_dir():
        raise FileNotFoundError(f"load_local_series: no existe el directorio de datos v3: {target_dir}")
    dates = pd.date_range(start=start, end=end, freq="MS")
    if len(dates) == 0:
        raise ValueError("load_local_series: rango de fechas vacio")
    raw: dict[str, list[float]] = {name: [] for name, _low, _high in LAT_BANDS}
    missing: list[str] = []
    latitudes: np.ndarray | None = None
    for stamp in dates:
        path = month_path(target_dir, int(stamp.year), int(stamp.month))
        if not path.exists():
            missing.append(f"{int(stamp.year):04d}-{int(stamp.month):02d}")
            for name in raw:
                raw[name].append(float("nan"))
            continue
        grid = np.asarray(np.load(path), dtype=np.float64)
        if grid.ndim != 2:
            raise ValueError(f"load_local_series: {path.name} no es 2-D, shape={grid.shape}")
        if latitudes is None:
            latitudes = np.asarray(grid_latitudes(GHANA_BBOX, int(grid.shape[0])), dtype=np.float64)
        elif int(grid.shape[0]) != latitudes.size:
            raise ValueError(f"load_local_series: {path.name} tiene {grid.shape[0]} filas, se esperaban {latitudes.size}")
        means = biome_monthly_means(grid, latitudes)
        for name, value in means.items():
            raw[name].append(float(value))
    if latitudes is None:
        raise ValueError(f"load_local_series: sin ficheros .npy en {target_dir} para el rango pedido")
    by_band = {name: np.asarray(values, dtype=np.float64) for name, values in raw.items()}
    return dates, by_band, latitudes, tuple(missing)


def load_v2_series_from_cache(
    cache_dir: Path | str,
    *,
    start: str,
    end: str,
) -> tuple[pd.DatetimeIndex, dict[str, np.ndarray]]:
    """Serie v2 por banda desde la cache ``.npy`` de VAL-003 (solo lectura)."""
    from mal_data_climate.evaluation.real_data import biome_monthly_means, grid_latitudes

    cache = Path(cache_dir)
    dates = pd.date_range(start=start, end=end, freq="MS")
    latitudes = np.asarray(grid_latitudes(GHANA_BBOX, 140), dtype=np.float64)
    raw: dict[str, list[float]] = {name: [] for name in ("coastal", "forest", "savanna")}
    for stamp in dates:
        path = cache / f"chirps_monthly_{int(stamp.year):04d}_{int(stamp.month):02d}.npy"
        if not path.exists():
            for name in raw:
                raw[name].append(float("nan"))
            continue
        grid = np.asarray(np.load(path), dtype=np.float64)
        means = biome_monthly_means(grid, latitudes)
        for name, value in means.items():
            raw[name].append(float(value))
    return dates, {name: np.asarray(values, dtype=np.float64) for name, values in raw.items()}


def _tercile_categories(values: np.ndarray) -> np.ndarray:
    """Categoria de tercil (0/1/2) de cada valor segun los terciles de la propia muestra."""
    finite = values[np.isfinite(values)]
    if finite.size == 0:
        return np.full(values.shape, -1, dtype=np.int64)
    low, high = np.percentile(finite, [100.0 / 3.0, 200.0 / 3.0])
    categories = np.digitize(values, [low, high])
    categories = np.where(np.isfinite(values), categories, -1)
    return categories.astype(np.int64)


def _calendar_anomalies(values: np.ndarray, months: np.ndarray) -> np.ndarray:
    """Anomalia respecto a la climatologia del mes calendario de la propia serie."""
    anomalies = np.full(values.shape, np.nan, dtype=np.float64)
    for month in range(1, 13):
        selection = months == month
        reference = values[selection]
        finite = reference[np.isfinite(reference)]
        if finite.size == 0:
            continue
        anomalies[selection] = values[selection] - float(finite.mean())
    return anomalies


def compare_v2_v3(
    dates: pd.DatetimeIndex,
    v2_by_band: dict[str, np.ndarray],
    v3_by_band: dict[str, np.ndarray],
) -> tuple[pd.DataFrame, dict[str, dict[str, float]]]:
    """Comparacion v2-vs-v3 por banda x mes calendario (consistencia interna).

    Sin gauges: esto mide cuanto cambia el producto al pasar de v2 a v3
    sobre Ghana, no quien tiene razon. Por banda y mes del calendario,
    en el periodo comun finito de ambas versiones: sesgo % medio
    ``100*(mean_v3-mean_v2)/mean_v2``, ratio de std (ddof=1) v3/v2 y
    hit-rate de terciles (cada version categorizada con **sus** terciles
    del periodo en esa banda-mes; acierto si la categoria no cambia).
    Resumen por banda: correlacion de anomalias JJAS (anomalias contra
    la climatologia mensual de cada version) y hit-rate de terciles
    JJAS agrupado (umbrales por banda-mes de cada version).
    """
    if set(v2_by_band) != set(v3_by_band) or not v2_by_band:
        raise ValueError(f"compare_v2_v3: bandas v2 {sorted(v2_by_band)} != bandas v3 {sorted(v3_by_band)}")
    months = np.asarray([int(stamp.month) for stamp in dates], dtype=np.int64)
    rows: list[dict[str, object]] = []
    summary: dict[str, dict[str, float]] = {}
    for band in v2_by_band:
        v2 = np.asarray(v2_by_band[band], dtype=np.float64)
        v3 = np.asarray(v3_by_band[band], dtype=np.float64)
        if v2.shape != v3.shape or v2.size != len(dates):
            raise ValueError(f"compare_v2_v3[{band}]: shapes v2={v2.shape} v3={v3.shape} != fechas ({len(dates)})")
        anom_v2 = _calendar_anomalies(v2, months)
        anom_v3 = _calendar_anomalies(v3, months)
        jjas = np.isin(months, np.array([6, 7, 8, 9], dtype=np.int64))
        pair = jjas & np.isfinite(anom_v2) & np.isfinite(anom_v3)
        corr_jjas = float(np.corrcoef(anom_v2[pair], anom_v3[pair])[0, 1]) if int(pair.sum()) >= 3 else float("nan")
        hits = 0
        total = 0
        for month in range(1, 13):
            sel = months == month
            both = sel & np.isfinite(v2) & np.isfinite(v3)
            n = int(both.sum())
            if n == 0:
                rows.append(
                    {
                        "band": band,
                        "month": month,
                        "n_years": 0,
                        "mean_v2_mm": float("nan"),
                        "mean_v3_mm": float("nan"),
                        "bias_pct": float("nan"),
                        "std_ratio_v3_v2": float("nan"),
                        "tercile_hit_rate": float("nan"),
                    }
                )
                continue
            x = v2[both]
            y = v3[both]
            mean_v2 = float(x.mean())
            mean_v3 = float(y.mean())
            bias_pct = float(100.0 * (mean_v3 - mean_v2) / mean_v2) if mean_v2 != 0.0 else float("nan")
            if n >= 2 and float(x.std(ddof=1)) > 0.0:
                std_ratio = float(y.std(ddof=1) / x.std(ddof=1))
            else:
                std_ratio = float("nan")
            cat_v2 = _tercile_categories(v2[sel])
            cat_v3 = _tercile_categories(v3[sel])
            valid = (cat_v2 >= 0) & (cat_v3 >= 0)
            agreed = cat_v2[valid] == cat_v3[valid]
            hit_rate = float(agreed.mean()) if agreed.size else float("nan")
            if month in (6, 7, 8, 9):
                hits += int(agreed.sum())
                total += int(agreed.size)
            rows.append(
                {
                    "band": band,
                    "month": month,
                    "n_years": n,
                    "mean_v2_mm": mean_v2,
                    "mean_v3_mm": mean_v3,
                    "bias_pct": bias_pct,
                    "std_ratio_v3_v2": std_ratio,
                    "tercile_hit_rate": hit_rate,
                }
            )
        summary[band] = {
            "jjas_anomaly_corr": corr_jjas,
            "jjas_tercile_hit_rate": float(hits / total) if total else float("nan"),
            "jjas_n_months": int(total),
        }
    table = pd.DataFrame(rows, columns=["band", "month", "n_years", "mean_v2_mm", "mean_v3_mm", "bias_pct", "std_ratio_v3_v2", "tercile_hit_rate"])
    return table, summary


def hindcast_skill_on_series(
    dates: pd.DatetimeIndex,
    precip_by_band: dict[str, np.ndarray],
    enso: np.ndarray,
    imputed_by_band: dict[str, np.ndarray] | None = None,
    *,
    config: object | None = None,
) -> dict[str, Any]:
    """Incumbente general (hindcast walk-forward, ONI) sobre una serie por bandas.

    Reusa ``evaluation.hindcast.run_hindcast`` tal cual: climatologia y
    regresion directa por horizonte ajustadas solo con datos < origen.
    Si se pasa ``imputed_by_band``, los casos con objetivo/predictor
    imputados se descartan del score con
    ``evaluation.real_data.filter_imputed_cases`` (la regla de VAL-003).
    Devuelve el skill global ``1 - CRPS_model/CRPS_clim`` y la tabla por
    banda/horizonte. Comparar con el -0,0532 global de VAL-003 exige el
    mismo periodo y la misma config: quien llame decide el recorte.
    """
    from mal_data_climate.evaluation.hindcast import HindcastConfig, crps_skill, run_hindcast
    from mal_data_climate.evaluation.real_data import filter_imputed_cases

    cfg = config if config is not None else HindcastConfig()
    if not isinstance(cfg, HindcastConfig):
        raise TypeError(f"hindcast_skill_on_series: config debe ser HindcastConfig, recibido {type(cfg).__name__}")
    result = run_hindcast(dates, precip_by_band, np.asarray(enso, dtype=np.float64), cfg)
    if imputed_by_band is not None:
        result = filter_imputed_cases(result, dates, {band: np.asarray(mask, dtype=bool) for band, mask in imputed_by_band.items()}, cfg)
    model_vals = np.asarray([case.crps_model for case in result.cases], dtype=np.float64)
    clim_vals = np.asarray([case.crps_clim for case in result.cases], dtype=np.float64)
    overall_model = float(model_vals.mean()) if model_vals.size else 0.0
    overall_clim = float(clim_vals.mean()) if clim_vals.size else 0.0
    return {
        "n_cases": int(len(result.cases)),
        "crps_model": overall_model,
        "crps_clim": overall_clim,
        "skill_global": float(crps_skill(overall_model, overall_clim)),
        "by_band_horizon": [entry.to_dict() for entry in result.by_biome_horizon],
        "config": cfg.to_dict(),
    }


def mj_jjas_incumbent_on_series(
    dates: pd.DatetimeIndex,
    precip_by_band: dict[str, np.ndarray],
    imputed_by_band: dict[str, np.ndarray] | None = None,
    *,
    sst_path: Path | str | None = None,
    oni_csv: Path | str | None = None,
    min_train_years: int = 8,
) -> dict[str, Any]:
    """Incumbente MJ->JJAS (ATL3+ONI) sobre el predictando dado, por banda.

    Reusa ``ml.eani_cani.evaluate_observed_walk_forward`` (la maquinaria
    del incumbente de VAL-003/CLIMATE-018: anomalias SST con
    climatologia expansiva por split, OLS gaussiano [ATL3, ONI] ajustado
    solo con años < Y, CRPS gaussiano de ``evaluation.hindcast``). La
    SST es el OISST local de ``data/raw/sst/`` y el ONI el CSV de CPC de
    ``data/raw/enso/oni.csv`` (``evaluation.real_data.align_enso``): sin
    red. El predictando es la serie que pase quien llama (v3 aqui); los
    años JJAS con algun mes imputado se excluyen del score dentro de la
    propia maquinaria. Reporta el CRPSS de ``atl3_nino34`` por banda tal
    cual (en v2: coastal +0,3102, forest +0,2181, savanna -0,0206).
    """
    import pandas as pd

    from mal_data_climate.evaluation.real_data import align_enso
    from mal_data_climate.ml.eani_cani import OBSERVED_MODEL_NAMES, evaluate_observed_walk_forward, load_oistt_monthly

    root = Path(__file__).resolve().parents[3]
    sst_file = Path(sst_path) if sst_path is not None else root / "data" / "raw" / "sst" / "oisst_v21_monthly_atlantic_40W20E_10S10N_1982-2020.nc"
    oni_file = Path(oni_csv) if oni_csv is not None else root / "data" / "raw" / "enso" / "oni.csv"
    for required in (sst_file, oni_file):
        if not required.is_file():
            raise FileNotFoundError(f"mj_jjas_incumbent_on_series: falta el fichero de datos: {required}")
    data = load_oistt_monthly(sst_file)
    sst_dates = pd.to_datetime({"year": data.years, "month": data.months, "day": np.ones(data.years.size, dtype=int)})
    oni_monthly = align_enso(pd.read_csv(oni_file), sst_dates)
    precip_months = np.asarray([int(stamp.month) for stamp in dates], dtype=np.int64)
    precip_years = np.asarray([int(stamp.year) for stamp in dates], dtype=np.int64)
    results = evaluate_observed_walk_forward(
        data.sst,
        data.latitudes,
        data.longitudes,
        data.months,
        data.years,
        oni_monthly,
        precip_by_band,
        precip_months,
        precip_years,
        imputed_by_band,
        min_train_years=int(min_train_years),
    )
    payload: dict[str, Any] = {
        "model_reference": "atl3_nino34",
        "models": [str(name) for name in OBSERVED_MODEL_NAMES],
        "min_train_years": int(min_train_years),
        "sst_file": str(sst_file),
        "oni_file": str(oni_file),
        "by_band": {},
    }
    by_band = payload["by_band"]
    assert isinstance(by_band, dict)
    for band, result in results.items():
        by_band[str(band)] = {
            "test_years": [int(year) for year in result.test_years.tolist()],
            "crps_climatology": float(result.crps_climatology),
            "crpss_by_model": {str(name): float(value) for name, value in result.crpss_by_model.items()},
            "crps_by_model_mean": {str(name): float(value) for name, value in result.crps_by_model_mean.items()},
        }
    return payload


def _synthetic_demo_series() -> tuple[pd.DatetimeIndex, dict[str, np.ndarray], dict[str, np.ndarray], np.ndarray]:
    """Fixture sintetica etiquetada para ``--demo`` (sin red, sin datos reales).

    v3 = v2 x 1.08 + ruido pequeno sobre una estacionalidad tipica de
    Ghana: la comparacion debe dar sesgo ~+8 %, ratio de std ~1 y
    correlaciones altas. Sirve para ejercitar la maquinaria, no afirma
    nada sobre el producto real.
    """
    rng = np.random.default_rng(20261215)
    dates = pd.date_range(start="2000-01-01", end="2018-03-01", freq="MS")
    n = len(dates)
    months = np.asarray([int(stamp.month) for stamp in dates], dtype=np.float64)
    t = np.arange(n, dtype=np.float64)
    enso = np.sin(2.0 * np.pi * t / 47.0) + 0.4 * rng.normal(size=n)
    bases = {"coastal": (70.0, 8), "forest": (130.0, 7), "savanna": (85.0, 6)}
    v2: dict[str, np.ndarray] = {}
    v3: dict[str, np.ndarray] = {}
    for band, (base, peak_month) in bases.items():
        seasonal = 1.0 + 0.55 * np.sin(2.0 * np.pi * (months - peak_month) / 12.0)
        series = np.clip(base * seasonal * np.exp(0.18 * enso * 0.3 + rng.normal(0.0, 0.22, size=n)), 0.5, None)
        v2[band] = series.astype(np.float64)
        v3[band] = np.clip(series * 1.08 + rng.normal(0.0, 1.5, size=n), 0.5, None).astype(np.float64)
    return dates, v2, v3, enso.astype(np.float64)


def run_demo() -> dict[str, object]:
    """``--demo`` offline: comparacion + hindcast sobre la fixture sintetizada."""
    from mal_data_climate.evaluation.hindcast import HindcastConfig

    dates, v2, v3, enso = _synthetic_demo_series()
    table, summary = compare_v2_v3(dates, v2, v3)
    hindcast = hindcast_skill_on_series(dates, v3, enso, config=HindcastConfig(n_boot=20))
    return {
        "source": "synthetic_fixture_chirps_v3_demo",
        "note": "FIXTURE SINTETICA etiquetada (v3 = 1.08*v2 + ruido): no son datos CHIRPS reales; solo ejercita la maquinaria offline.",
        "n_months": int(len(dates)),
        "comparison": {"table": table.to_dict(orient="records"), "summary_by_band": summary},
        "hindcast_v3_synthetic": hindcast,
    }


def _print_comparison(table: pd.DataFrame, summary: dict[str, dict[str, float]]) -> None:
    """Imprime la tabla v2-vs-v3 y el resumen JJAS por banda."""
    pd.set_option("display.width", 200)
    print(table.to_string(index=False, float_format=lambda value: f"{value:.4f}"))
    print("\nResumen JJAS por banda (consistencia interna, sin gauges):")
    for band, values in summary.items():
        print(
            f"  {band:8s} corr_anomalias_JJAS={values['jjas_anomaly_corr']:+.4f}  "
            f"terciles_JJAS={values['jjas_tercile_hit_rate']:.4f}  (n_JJAS={int(values['jjas_n_months'])})"
        )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CHIRPS v3.0 en Ghana: loader por ventana, materializacion, comparacion v2-v3 e incumbente")
    parser.add_argument("--demo", action="store_true", help="offline: fixture sintetica etiquetada (comparacion + hindcast)")
    parser.add_argument("--materialize", action="store_true", help="descarga/materializa la serie mensual de Ghana con manifiesto sha256")
    parser.add_argument("--compare", action="store_true", help="compara v2 (cache local) vs v3 (data/raw/chirps_v3) por banda x mes")
    parser.add_argument("--incumbent", action="store_true", help="re-ejecuta MJ->JJAS ATL3+ONI y el hindcast general sobre el predictando v3")
    parser.add_argument("--out-dir", type=Path, default=default_data_dir(), help="directorio de la serie v3 (defecto: data/raw/chirps_v3)")
    parser.add_argument("--v2-cache-dir", type=Path, default=Path(__file__).resolve().parents[3] / "data" / "raw" / "chirps" / ".cache")
    parser.add_argument("--start-year", type=int, default=DEFAULT_START_YEAR)
    parser.add_argument("--end-year", type=int, default=DEFAULT_END_YEAR)
    parser.add_argument("--product", choices=list(PRODUCTS), default=PRODUCT_COG_GLOBAL)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--pause", type=float, default=None, help="pausa de cortesia entre peticiones (defecto: 1.0 s con tif_africa, 0 con COG)")
    parser.add_argument("--force", action="store_true", help="re-descargar / reescribir aunque exista")
    args = parser.parse_args(argv)

    if args.demo:
        payload = run_demo()
        demo_table = payload["comparison"]
        assert isinstance(demo_table, dict)
        table = pd.DataFrame(demo_table["table"])
        summary_raw = demo_table["summary_by_band"]
        assert isinstance(summary_raw, dict)
        summary = {str(band): {str(k): float(v) for k, v in values.items()} for band, values in summary_raw.items() if isinstance(values, dict)}
        print("DEMO SINTETICA ETIQUETADA — v3 = 1.08*v2 + ruido; NO son datos CHIRPS reales")
        _print_comparison(table, summary)
        hindcast = payload["hindcast_v3_synthetic"]
        assert isinstance(hindcast, dict)
        print(f"\nHindcast walk-forward (sintetico, sobre v3 ficticia): skill global = {float(hindcast['skill_global']):+.4f} (n_casos={int(hindcast['n_cases'])})")
        return 0

    if not (args.materialize or args.compare or args.incumbent):
        parser.print_help()
        return 2

    years = list(range(int(args.start_year), int(args.end_year) + 1))
    if args.materialize:
        pause = float(args.pause) if args.pause is not None else (AFRICA_TIF_PAUSE_SECONDS if args.product == PRODUCT_TIF_AFRICA else 0.0)
        manifest_path = materialize_chirps_v3(
            years,
            out_dir=args.out_dir,
            product=str(args.product),
            workers=int(args.workers),
            pause_seconds=pause,
            force=bool(args.force),
        )
        print(f"manifiesto: {manifest_path}")
        return 0

    start = f"{int(args.start_year):04d}-01-01"
    end = f"{int(args.end_year):04d}-12-01"
    dates_v3, v3_by_band, _latitudes, missing = load_local_series(args.out_dir, start=start, end=end)
    dates_v2, v2_by_band = load_v2_series_from_cache(args.v2_cache_dir, start=start, end=end)
    if not dates_v3.equals(dates_v2):  # pragma: no cover - mismo rango por construccion
        raise ValueError("las fechas v2 y v3 no alinean")
    # Huecos a NaN en ambas antes de comparar (sin rellenar: la comparacion usa pares finitos).
    table, summary = compare_v2_v3(dates_v3, v2_by_band, v3_by_band)
    print(f"Comparacion v2-vs-v3 {start}..{end} (meses v3 ausentes: {list(missing)}; consistencia interna, sin gauges)")
    _print_comparison(table, summary)

    if args.incumbent:
        from mal_data_climate.evaluation.real_data import align_enso, fill_gaps_past_only

        root = Path(__file__).resolve().parents[3]
        oni_csv = root / "data" / "raw" / "enso" / "oni.csv"
        filled: dict[str, np.ndarray] = {}
        imputed: dict[str, np.ndarray] = {}
        for band, series in v3_by_band.items():
            filled_series, mask = fill_gaps_past_only(np.asarray(series, dtype=np.float64))
            filled[band] = filled_series
            imputed[band] = np.asarray(mask, dtype=bool)
        enso = align_enso(pd.read_csv(oni_csv), dates_v3)
        hindcast = hindcast_skill_on_series(dates_v3, filled, enso, imputed)
        print(f"\nHindcast general sobre v3 ({start}..{end}): skill global = {float(hindcast['skill_global']):+.4f} (n_casos={int(hindcast['n_cases'])})")
        print("(referencia v2 VAL-003, otro periodo/config: -0,0532 global en 2000-2018; comparar con la misma ventana en el doc 26)")
        payload = mj_jjas_incumbent_on_series(dates_v3, filled, imputed)
        print("\nIncumbente MJ->JJAS ATL3+ONI sobre v3 (CRPSS por banda, tal cual):")
        by_band = payload["by_band"]
        assert isinstance(by_band, dict)
        for band, values in by_band.items():
            assert isinstance(values, dict)
            crpss = values["crpss_by_model"]
            assert isinstance(crpss, dict)
            print(f"  {band:8s} ATL3+ONI CRPSS={float(crpss['atl3_nino34']):+.4f}  test={values['test_years']}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
