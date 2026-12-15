"""CHIRPS v2.0 (CHC/UCSB): precipitacion mensual y diaria.

Los COG de CHIRPS son globales (7200x2000 px, 0.05 grados, float32) y se
sirven sin autenticacion. No hace falta bajarlos: se abre la URL con GDAL y
se lee solo la ventana del AOI (~8 s en vez de 25 MB por mes).

Ojo con las unidades: el COG **mensual** de CHIRPS v2.0 guarda la
**acumulacion mensual en mm** (el total del mes, no la media diaria). Para
pasar a mm/dia hay que dividir por los dias de cada mes (28/29/30/31): helper
`chirps_monthly_mm_per_day`. El COG **diario** si guarda mm/dia.
"""

from __future__ import annotations

import json
import warnings
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Iterable, Sequence

import numpy as np
import pandas as pd
import rasterio
import requests
import xarray as xr
from rasterio.errors import RasterioIOError

from mal_data_climate.data.budget import replace_file
from mal_data_climate.data.download.base import (
    BBox,
    DEFAULT_WORKERS,
    bbox_window,
    retry_call,
    utc_now,
    write_manifest_entry,
)
from mal_data_climate.data.regions import AOI
from mal_data_climate.utils import paths

if TYPE_CHECKING:
    from mal_data_climate.data.window import Window

CHIRPS_SOURCE = "https://data.chc.ucsb.edu/products/CHIRPS/v2.0/"
CHIRPS_VERSION = "CHIRPS v2.0"
CHIRPS_LICENSE = "CC-BY-4.0"
CHIRPS_ATTRIBUTION = "CHIRPS v2.0 — Climate Hazards Center, UC Santa Barbara"

# El CHC movio el arbol de productos: la ruta historica ``CHIRPS-2.0/``
# responde 404 desde 2026 y los COG viven en ``CHIRPS/v2.0/`` (verificado
# 2026-12-15; el mismo COG en la ruta nueva devuelve 200).
CHIRPS_MONTHLY_URL = "https://data.chc.ucsb.edu/products/CHIRPS/v2.0/global_monthly/cogs/chirps-v2.0.{year:04d}.{month:02d}.cog"
CHIRPS_DAILY_URL = "https://data.chc.ucsb.edu/products/CHIRPS/v2.0/global_daily/cogs/p05/{year:04d}/chirps-v2.0.{year:04d}.{month:02d}.{day:02d}.cog"

#: Los COG de CHIRPS no llevan tag nodata: el valor -9999 lo es.
CHIRPS_NODATA = -9999.0

#: Unidades del COG **mensual**: acumulacion del mes en mm (no mm/dia).
CHIRPS_MONTHLY_UNITS = "mm"

#: Unidades del COG **diario**: tasa diaria en mm/dia.
CHIRPS_DAILY_UNITS = "mm/day"

#: Intentos y espera de cada lectura mensual (fallos de red del CHC).
CHIRPS_READ_ATTEMPTS = 3
CHIRPS_READ_DELAY = 1.0

#: Carpeta (dentro de data/raw/chirps) donde se cachean los meses ya bajados.
CHIRPS_CACHE_DIRNAME = ".cache"


def default_cache_dir() -> Path:
    """Carpeta por defecto del cache de CHIRPS: data/raw/chirps/.cache."""
    return Path(paths.RAW_DATA_DIR) / "chirps" / CHIRPS_CACHE_DIRNAME


def chirps_monthly_url(year: int, month: int) -> str:
    """URL del COG mensual de CHIRPS."""
    return CHIRPS_MONTHLY_URL.format(year=year, month=month)


def chirps_daily_url(year: int, month: int, day: int) -> str:
    """URL del COG diario de CHIRPS."""
    return CHIRPS_DAILY_URL.format(year=year, month=month, day=day)


def read_chirps_window(url: str, bbox: BBox) -> np.ndarray:
    """Lee solo la ventana del AOI de un COG de CHIRPS.

    Devuelve un array (n_rows, n_cols) float32 con NaN donde el dato no
    existe (mar del Norte y fuera de la cobertura). Reintenta ante fallos
    de red: el servidor del CHC se cae de vez en cuando.
    """
    return retry_call(
        lambda: _read_chirps_window(url, bbox),
        attempts=CHIRPS_READ_ATTEMPTS,
        base_delay=CHIRPS_READ_DELAY,
        exceptions=(RasterioIOError, requests.RequestException),
    )


def _read_chirps_window(url: str, bbox: BBox) -> np.ndarray:
    """Una lectura de la ventana (sin reintentos)."""
    with rasterio.open(url) as source:
        window = bbox_window(source.transform, bbox)
        data = source.read(1, window=window)
    values = np.asarray(data, dtype="float32")
    values[values == CHIRPS_NODATA] = np.nan
    return values


def _read_cog_with_retry(url: str, bbox: BBox, *, cache_dir: Path | str | None, product: str) -> Window:
    """Lee una ventana de CHIRPS con los reintentos de siempre (red del CHC)."""
    from mal_data_climate.data.window import read_cog_window

    return retry_call(
        lambda: read_cog_window(url, bbox, cache_dir=cache_dir, product=product),
        attempts=CHIRPS_READ_ATTEMPTS,
        base_delay=CHIRPS_READ_DELAY,
        exceptions=(RasterioIOError, requests.RequestException),
    )


def _window_coords(window: Window) -> tuple[np.ndarray, np.ndarray]:
    """Centros de celda (lat descendente, lon ascendente) de una ventana leida."""
    transform = window.transform
    n_rows, n_cols = window.array.shape
    lon = transform.c + (np.arange(n_cols) + 0.5) * transform.a
    lat = transform.f + (np.arange(n_rows) + 0.5) * transform.e
    return lat.astype("float64"), lon.astype("float64")


def _chirps_dataset(
    windows: Sequence[Window],
    periods: Sequence[tuple[int, ...]],
    *,
    units: str,
    bbox: BBox,
) -> xr.Dataset:
    """Apila las ventanas de CHIRPS en un Dataset (time, lat, lon) con NaN."""
    arrays: list[np.ndarray] = []
    for window in windows:
        values = np.asarray(window.array, dtype="float32")
        values[values == CHIRPS_NODATA] = np.nan
        arrays.append(values)
    stacked = np.stack(arrays, axis=0)
    lat, lon = _window_coords(windows[0])
    times = np.array(
        [np.datetime64(f"{period[0]:04d}-{period[1]:02d}-01" if len(period) == 2 else f"{period[0]:04d}-{period[1]:02d}-{period[2]:02d}") for period in periods]
    )
    dataset = xr.Dataset(
        {"precip": (("time", "lat", "lon"), stacked)},
        coords={"time": times, "lat": lat, "lon": lon},
        attrs={
            "source": CHIRPS_SOURCE,
            "version": CHIRPS_VERSION,
            "license": CHIRPS_LICENSE,
            "units": units,
            "bbox": [float(value) for value in bbox],
            "hrefs": [window.href.partition("?")[0] for window in windows],
            "window": [[float(window.window.col_off), float(window.window.row_off), float(window.window.width), float(window.window.height)] for window in windows],
            "array_bytes": int(sum(window.array_bytes or 0 for window in windows)),
            "cache_hit": all(window.cache_hit for window in windows),
        },
    )
    dataset["precip"].attrs["units"] = units
    return dataset


def load_chirps_monthly_window(
    aoi: AOI,
    years: Sequence[int],
    months: Sequence[int] | None = None,
    cache_dir: Path | str | None = None,
) -> xr.Dataset:
    """Precipitacion mensual de CHIRPS leida por ventana, un COG por mes.

    Devuelve un Dataset (time, lat, lon) con la ventana del AOI a 0.05 grados.
    El COG mensual no trae tag de nodata: el valor ausente es -9999 y aqui se
    declara explicitamente (sale NaN).
    """
    selected_months = tuple(range(1, 13)) if months is None else tuple(int(month) for month in months)
    periods = [(int(year), int(month)) for year in years for month in selected_months]
    if not periods:
        raise ValueError("no hay meses que leer")
    windows = [_read_cog_with_retry(chirps_monthly_url(year, month), aoi.bbox, cache_dir=cache_dir, product="chirps_monthly") for year, month in periods]
    return _chirps_dataset(windows, periods, units=CHIRPS_MONTHLY_UNITS, bbox=aoi.bbox)


def _as_date(value: date | str | Sequence[int]) -> tuple[int, int, int]:
    """Normaliza una fecha a (ano, mes, dia)."""
    if isinstance(value, date):
        return (value.year, value.month, value.day)
    if isinstance(value, str):
        year, month, day = value.split("-")
        return (int(year), int(month), int(day))
    return (int(value[0]), int(value[1]), int(value[2]))


def load_chirps_daily_window(
    aoi: AOI,
    dates: Sequence[date | str | Sequence[int]],
    cache_dir: Path | str | None = None,
) -> xr.Dataset:
    """Precipitacion diaria de CHIRPS leida por ventana, un COG por dia.

    Devuelve un Dataset (time, lat, lon) con la ventana del AOI a 0.05 grados.
    El valor ausente (-9999) sale como NaN.
    """
    periods = [_as_date(value) for value in dates]
    if not periods:
        raise ValueError("no hay dias que leer")
    windows = [_read_cog_with_retry(chirps_daily_url(year, month, day), aoi.bbox, cache_dir=cache_dir, product="chirps_daily") for year, month, day in periods]
    return _chirps_dataset(windows, periods, units=CHIRPS_DAILY_UNITS, bbox=aoi.bbox)


class MonthCache:
    """Cache de los meses ya descargados, reanudable.

    Un `.npy` por mes (float32, 140x100 -> 56 KB; 528 meses -> ~30 MB). La
    escritura es atomica (`.part` + `os.replace`): un mes se queda entero o
    no esta, nunca a medias.

    El cache pertenece a un AOI: si el bbox cambia, se descarta entero (los
    meses de otro AOI no valen).
    """

    def __init__(self, directory: Path | str, bbox: BBox, *, read_enabled: bool = True, force: bool = False) -> None:
        self.directory = Path(directory)
        self.bbox = tuple(float(value) for value in bbox)
        self.read_enabled = read_enabled
        self.force = force
        self._stored: list[float] | None = None

    def path(self, year: int, month: int) -> Path:
        """Ruta del `.npy` de un mes."""
        return self.directory / f"chirps_monthly_{year:04d}_{month:02d}.npy"

    def prepare(self) -> None:
        """Deja el cache coherente con el AOI (lo vacia si es de otro)."""
        self.directory.mkdir(parents=True, exist_ok=True)
        stored = self._read_bbox()
        if stored is not None and stored != list(self.bbox):
            for path in self.directory.glob("chirps_monthly_*.npy"):
                path.unlink(missing_ok=True)
        self._meta_path().write_text(json.dumps({"bbox": list(self.bbox)}, indent=2) + "\n", encoding="utf-8")
        self._stored = list(self.bbox)

    def load(self, year: int, month: int) -> np.ndarray | None:
        """El mes del cache, o None si no esta (o no se puede leer)."""
        if not self.read_enabled or self._stored != list(self.bbox):
            return None
        path = self.path(year, month)
        if not path.exists():
            return None
        try:
            values = np.load(path)
        except (OSError, ValueError):
            return None
        return np.asarray(values, dtype="float32")

    def save(self, year: int, month: int, values: np.ndarray) -> None:
        """Guarda el mes en el cache (escritura atomica)."""
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.path(year, month)
        partial = path.with_name(path.name + ".part")
        with open(partial, "wb") as handle:
            np.save(handle, np.asarray(values, dtype="float32"))
        replace_file(partial, path, force=self.force)

    def _meta_path(self) -> Path:
        return self.directory / "bbox.json"

    def _read_bbox(self) -> list[float] | None:
        """El AOI con el que se hizo el cache, o None si no se sabe."""
        meta = self._meta_path()
        if not meta.exists():
            return None
        try:
            payload = json.loads(meta.read_text(encoding="utf-8"))
            return [float(value) for value in payload.get("bbox", [])]
        except (OSError, ValueError, TypeError):
            return None


def _fetch_month(year: int, month: int, bbox: BBox, cache: MonthCache) -> np.ndarray:
    """Descarga un mes (con reintentos) y lo deja en el cache."""
    values = read_chirps_window(chirps_monthly_url(year, month), bbox)
    cache.save(year, month, values)
    return values


def download_chirps_monthly(
    years: Sequence[int],
    bbox: BBox,
    out_path: Path | str,
    workers: int = DEFAULT_WORKERS,
    *,
    months: Sequence[int] = tuple(range(1, 13)),
    force: bool = False,
    progress: Callable[[str], None] | None = print,
    cache_dir: Path | None = None,
    use_cache: bool = True,
) -> Path:
    """Descarga CHIRPS mensual y escribe un unico NetCDF con todos los meses.

    El NetCDF se escribe una sola vez al final (no 528 ficheros): dims
    (time, lat, lon), variable `precip` con la **acumulacion mensual en mm**
    (el total del mes; para mm/dia, `chirps_monthly_mm_per_day`).

    Cada mes recortado se guarda en el cache (`data/raw/chirps/.cache`): si el
    proceso se corta a mitad, al reejecutarlo continua donde lo dejo sin
    volver a pedir al servidor los meses ya bajados. Con `force` (o
    `use_cache=False`) el cache no se lee: se re-descarga todo (y el cache se
    queda al dia). El NetCDF solo se materializa si cabe en el presupuesto de
    datos (10 GB por defecto; `force` lo salta).
    """
    destination = Path(out_path)
    if destination.exists() and destination.stat().st_size > 0 and not force:
        if progress:
            progress(f"  CHIRPS mensual ya existe: {destination} (usa --force para rehacerlo)")
        return destination

    periods = [(int(year), int(month)) for year in years for month in months]
    if not periods:
        raise ValueError("no hay meses que descargar")

    cache = MonthCache(
        cache_dir if cache_dir is not None else default_cache_dir(),
        bbox,
        read_enabled=use_cache and not force,
        force=force,
    )
    cache.prepare()

    values: dict[tuple[int, int], np.ndarray] = {}
    pending: list[tuple[int, int]] = []
    for year, month in periods:
        cached = cache.load(year, month)
        if cached is None:
            pending.append((year, month))
        else:
            values[(year, month)] = cached

    if progress:
        progress(f"  CHIRPS mensual: {len(periods)} meses ({len(values)} en cache), {workers} workers")

    with ThreadPoolExecutor(max_workers=max(1, workers)) as executor:
        futures = {executor.submit(_fetch_month, year, month, bbox, cache): (year, month) for year, month in pending}
        for future in as_completed(futures):
            year, month = futures[future]
            values[(year, month)] = future.result()
            if progress and len(values) % 12 == 0:
                progress(f"    {len(values)}/{len(periods)} meses")

    stacked = np.stack([values[(year, month)] for year, month in periods], axis=0).astype("float32")
    lat, lon = _grid_coords(bbox, stacked.shape[1], stacked.shape[2])
    times = np.array([np.datetime64(f"{year:04d}-{month:02d}-01") for year, month in periods])

    dataset = xr.Dataset(
        {"precip": (("time", "lat", "lon"), stacked)},
        coords={"time": times, "lat": lat, "lon": lon},
        attrs={
            "Conventions": "CF-1.8",
            "title": "CHIRPS v2.0 precipitation — Ghana AOI",
            "source": CHIRPS_SOURCE,
            "version": CHIRPS_VERSION,
            "license": CHIRPS_LICENSE,
            "units": CHIRPS_MONTHLY_UNITS,
            "bbox": [float(v) for v in bbox],
            "retrieved_at": utc_now(),
            "institution": "Climate Hazards Center, UC Santa Barbara",
            "comment": (
                "Precipitacion mensual acumulada en mm (el total del mes, no la media diaria). "
                "Para obtener mm/dia dividir por el numero de dias del mes. "
                "NaN = sin dato (fuera de cobertura)."
            ),
        },
    )
    dataset["precip"].attrs.update(
        {
            "units": CHIRPS_MONTHLY_UNITS,
            "long_name": "precipitation amount",
            "standard_name": "precipitation_amount",
            "cell_methods": "time: sum within days time: sum within months",
        }
    )
    dataset["lat"].attrs.update({"units": "degrees_north", "standard_name": "latitude", "axis": "Y"})
    dataset["lon"].attrs.update({"units": "degrees_longitude", "standard_name": "longitude", "axis": "X"})

    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".tmp")
    dataset.to_netcdf(temporary, format="NETCDF4", engine="netcdf4", encoding={"precip": {"_FillValue": np.float32(np.nan)}})
    dataset.close()
    replace_file(temporary, destination, force=force)

    write_manifest_entry(
        "chirps",
        source_url=CHIRPS_SOURCE,
        retrieved_at=utc_now(),
        bbox=list(bbox),
        crs="EPSG:4326",
        license_=CHIRPS_LICENSE,
        attribution=CHIRPS_ATTRIBUTION,
        files=[destination],
    )
    return destination


def download_chirps_daily(
    years: Sequence[int],
    bbox: BBox,
    out_path: Path | str,
    workers: int = DEFAULT_WORKERS,
    *,
    months: Sequence[int] = tuple(range(1, 13)),
    force: bool = False,
    progress: Callable[[str], None] | None = print,
) -> Path:
    """Descarga CHIRPS diario y escribe un NetCDF con dias y meses.

    Son ~16 000 ficheros diarios: la descarga masiva la lanza el lider, no el
    arnes. La funcion esta implementada y probada con un caso pequeno.

    El NetCDF queda registrado en data/raw/manifest.json (sha256, licencia,
    atribucion y fecha) tanto si se descarga ahora como si ya estaba en disco:
    el manifiesto tiene que poder regenerarse sin volver a bajar 41 MB. Solo
    se materializa si cabe en el presupuesto de datos (10 GB por defecto;
    `force` lo salta).
    """
    destination = Path(out_path)
    if destination.exists() and destination.stat().st_size > 0 and not force:
        if progress:
            progress(f"  CHIRPS diario ya existe: {destination} (usa --force para rehacerlo)")
        write_daily_manifest(destination, bbox)
        return destination

    import calendar

    periods: list[tuple[int, int, int]] = []
    for year in years:
        for month in months:
            for day in range(1, calendar.monthrange(int(year), int(month))[1] + 1):
                periods.append((int(year), int(month), day))
    if not periods:
        raise ValueError("no hay dias que descargar")

    if progress:
        progress(f"  CHIRPS diario: {len(periods)} dias, {workers} workers")

    values: list[np.ndarray] = []
    with ThreadPoolExecutor(max_workers=max(1, workers)) as executor:
        futures = [executor.submit(read_chirps_window, chirps_daily_url(year, month, day), bbox) for year, month, day in periods]
        for index, future in enumerate(futures):
            values.append(future.result())
            if progress and (index + 1) % 100 == 0:
                progress(f"    {index + 1}/{len(periods)} dias")

    stacked = np.stack(values, axis=0).astype("float32")
    lat, lon = _grid_coords(bbox, stacked.shape[1], stacked.shape[2])
    times = np.array([np.datetime64(f"{year:04d}-{month:02d}-{day:02d}") for year, month, day in periods])

    dataset = xr.Dataset(
        {"precip": (("time", "lat", "lon"), stacked)},
        coords={"time": times, "lat": lat, "lon": lon},
        attrs={
            "Conventions": "CF-1.8",
            "title": "CHIRPS v2.0 daily precipitation — Ghana AOI",
            "source": CHIRPS_SOURCE,
            "version": CHIRPS_VERSION,
            "license": CHIRPS_LICENSE,
            "units": CHIRPS_DAILY_UNITS,
            "bbox": [float(v) for v in bbox],
            "retrieved_at": utc_now(),
            "institution": "Climate Hazards Center, UC Santa Barbara",
            "comment": "Precipitacion diaria en mm/dia. NaN = sin dato (fuera de cobertura).",
        },
    )
    dataset["precip"].attrs.update({"units": CHIRPS_DAILY_UNITS, "long_name": "precipitation rate"})
    dataset["lat"].attrs.update({"units": "degrees_north", "standard_name": "latitude", "axis": "Y"})
    dataset["lon"].attrs.update({"units": "degrees_longitude", "standard_name": "longitude", "axis": "X"})

    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".tmp")
    dataset.to_netcdf(temporary, format="NETCDF4", engine="netcdf4", encoding={"precip": {"_FillValue": np.float32(np.nan)}})
    dataset.close()
    replace_file(temporary, destination, force=force)
    write_daily_manifest(destination, bbox)
    return destination


def write_daily_manifest(destination: Path | str, bbox: BBox) -> Path:
    """Registra el NetCDF diario de CHIRPS en data/raw/manifest.json.

    La fecha es la de escritura del fichero (ISO-8601 UTC): asi el manifiesto
    se puede regenerar desde el fichero local sin volver a descargarlo.
    """
    path = Path(destination)
    retrieved_at = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).replace(microsecond=0).isoformat()
    return write_manifest_entry(
        "chirps_daily",
        source_url=CHIRPS_SOURCE,
        retrieved_at=retrieved_at,
        bbox=list(bbox),
        crs="EPSG:4326",
        license_=CHIRPS_LICENSE,
        attribution=CHIRPS_ATTRIBUTION,
        files=[path],
    )


def _grid_coords(bbox: BBox, n_rows: int, n_cols: int) -> tuple[np.ndarray, np.ndarray]:
    """Centros de celda de la ventana leida, en lat descendente."""
    west, south, east, north = bbox
    lon = west + (east - west) * (np.arange(n_cols) + 0.5) / n_cols
    lat = north - (north - south) * (np.arange(n_rows) + 0.5) / n_rows
    return lat.astype("float64"), lon.astype("float64")


def read_chirps_monthly(path: Path | str) -> xr.Dataset:
    """Abre el NetCDF de CHIRPS mensual en memoria."""
    with xr.open_dataset(path) as dataset:
        return dataset.load()


def chirps_monthly_mm_per_day(dataset: xr.Dataset) -> xr.DataArray:
    """Pasa el mensual de CHIRPS (acumulacion en mm) a tasa diaria (mm/dia).

    Divide cada mes por su numero de dias (28/29/30/31), vectorizado sobre
    `time`. Es la conversion que exige el mensual de CHIRPS v2.0, que guarda
    el **total** del mes: sin ella, el valor se lee 30 veces menor.
    """
    times = pd.DatetimeIndex(np.asarray(dataset["time"].values))
    days = times.days_in_month.to_numpy(dtype="float64")
    divisor = xr.DataArray(days, dims=("time",), coords={"time": dataset["time"]})
    return dataset["precip"] / divisor


def chirps_cell_table(dataset: xr.Dataset) -> pd.DataFrame:
    """Celda x mes: estadisticos de la precipitacion en cada celda.

    Una fila por celda de la rejilla y mes del calendario, con la media, el
    minimo, el maximo y la desviacion tipica entre los anos del **total
    mensual acumulado en mm** (`precip_mean_mm`, `precip_min_mm`,
    `precip_max_mm`, `precip_std_mm`), su equivalente en tasa diaria
    (`precip_mean_mm_per_day`) y el numero de anos con dato.
    """
    precip = np.asarray(dataset["precip"].values, dtype="float64")
    per_day = np.asarray(chirps_monthly_mm_per_day(dataset).values, dtype="float64")
    months = np.asarray(dataset["time"].dt.month.values)
    lat = np.asarray(dataset["lat"].values, dtype="float64")
    lon = np.asarray(dataset["lon"].values, dtype="float64")
    n_rows, n_cols = precip.shape[1], precip.shape[2]

    lon_flat = np.tile(lon, n_rows)
    lat_flat = np.repeat(lat, n_cols)

    frames: list[pd.DataFrame] = []
    for month in range(1, 13):
        selection = precip[months == month]
        if selection.size == 0:
            continue
        selection_day = per_day[months == month]
        # Celdas sin ningun dato (mar, fuera de cobertura) salen como NaN:
        # numpy avisa por cada statistics de un slice vacio.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            with np.errstate(invalid="ignore"):
                mean = np.nanmean(selection, axis=0)
                minimum = np.nanmin(selection, axis=0)
                maximum = np.nanmax(selection, axis=0)
                std = np.nanstd(selection, axis=0)
                mean_day = np.nanmean(selection_day, axis=0)
        years = np.sum(~np.isnan(selection), axis=0)
        frames.append(
            pd.DataFrame(
                {
                    "lon": lon_flat,
                    "lat": lat_flat,
                    "month": month,
                    "precip_mean_mm": mean.ravel(),
                    "precip_min_mm": minimum.ravel(),
                    "precip_max_mm": maximum.ravel(),
                    "precip_std_mm": std.ravel(),
                    "precip_mean_mm_per_day": mean_day.ravel(),
                    "n_years": years.ravel(),
                }
            )
        )
    if not frames:
        return pd.DataFrame(
            columns=["lon", "lat", "month", "precip_mean_mm", "precip_min_mm", "precip_max_mm", "precip_std_mm", "precip_mean_mm_per_day", "n_years"]
        )
    return pd.concat(frames, ignore_index=True)


def chirps_regional_series(dataset: xr.Dataset) -> pd.DataFrame:
    """Serie regional: estadisticos de la precipitacion sobre todo el AOI.

    Una fila por (año, mes) con la media espacial del **total mensual
    acumulado en mm** (`precip_mm`), su equivalente en tasa diaria
    (`precip_mm_per_day`) y los percentiles 10/50/90 del total mensual en mm
    sobre las celdas con dato.
    """
    precip = np.asarray(dataset["precip"].values, dtype="float64")
    times = pd.DatetimeIndex(np.asarray(dataset["time"].values))

    rows: list[dict[str, float | int]] = []
    for index, stamp in enumerate(times):
        values = precip[index].ravel()
        values = values[~np.isnan(values)]
        if values.size == 0:
            rows.append(
                {
                    "year": int(stamp.year),
                    "month": int(stamp.month),
                    "precip_mm": np.nan,
                    "precip_mm_per_day": np.nan,
                    "p10_mm": np.nan,
                    "p50_mm": np.nan,
                    "p90_mm": np.nan,
                    "n_cells": 0,
                }
            )
            continue
        mean = float(values.mean())
        rows.append(
            {
                "year": int(stamp.year),
                "month": int(stamp.month),
                "precip_mm": mean,
                "precip_mm_per_day": mean / int(stamp.days_in_month),
                "p10_mm": float(np.percentile(values, 10)),
                "p50_mm": float(np.percentile(values, 50)),
                "p90_mm": float(np.percentile(values, 90)),
                "n_cells": int(values.size),
            }
        )
    return pd.DataFrame(rows, columns=["year", "month", "precip_mm", "precip_mm_per_day", "p10_mm", "p50_mm", "p90_mm", "n_cells"])
