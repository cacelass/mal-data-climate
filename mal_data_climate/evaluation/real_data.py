"""Datos reales para el hindcast VAL-001: cache CHIRPS mensual + ONI de CPC.

Fuentes (verificadas ejecutando, no asumidas):

- Precipitacion: cache local ``data/raw/chirps/.cache/chirps_monthly_*.npy``
  (CHIRPS v2.0 mensual, acumulacion mm/mes, float32 140x100, rejilla
  0.05 grados sobre el bbox de Ghana ``[-3.5, 4.5, 1.5, 11.5]``, segun
  ``bbox.json`` de la propia cache). La coordenada de latitudes se
  reconstruye con la misma formula de centros de celda que
  ``data/download/chirps.py::_grid_coords`` (lat descendente).
  El intento de completar 2019-2024 con el loader existente
  (``download_chirps_monthly`` 1981-2024, bbox Ghana) fallo en esta sesion
  con ``rasterio.errors.RasterioIOError: HTTP response code: 404`` del
  servidor CHC (la ruta COG actual devuelve 404 incluso para meses que si
  estan en cache, p. ej. 1981.01). Por eso la serie real usada aqui es
  2000-01-01..2018-03-01 de la cache, con 5 meses ausentes (ver huecos).
- ENSO: ONI de NOAA CPC (``https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt``),
  descargado a ``data/raw/enso/oni.csv`` (columnas ``year,month,oni``).
  El fichero CPC lista triadas trimestrales (DJF, JFM, ...); cada valor se
  asigna a su **mes central** (DJF->enero, JFM->febrero, ..., NDJ->diciembre)
  y se usa como indice ENSO mensual. Procedencia (URL, fecha de descarga y
  sha256) viaja en el payload JSON.

Biomas = bandas de latitud explicitas (NO una mascara ecologica):

No existe mascara de biomas/Koppen por celda en el repo
(``references/04-climate-ml-design.md``: «No existe clasificacion Koppen ni
WHO en el repo»; ``data/catalog/regions.v1.json`` solo trae el bbox de Ghana
y el distrito de Kumasi). Por tanto se estratifica por latitud con los
limites documentados en :data:`LAT_BANDS`: ``coastal`` (< 6.0 deg, franja
costera sur), ``forest`` (6.0-8.5 deg, cinturon forestal centrado en Kumasi
~6.7 deg) y ``savanna`` (>= 8.5 deg, norte). Los nombres coinciden con los
de la fixture sintetica por comparabilidad, pero son estratos de latitud,
no biomas ecologicos pixel a pixel.

Huecos (sin fuga temporal):

Meses sin fichero en cache dentro del rango (2014-07, 2015-09, 2016-07,
2016-12, 2018-02) quedan NaN tras la agregacion y se rellenan con el
**ultimo valor observado** (LOCF, solo pasado: ningun hueco usa datos
futuros). Los casos de hindcast cuyo objetivo es un mes imputado, o cuyo
predictor (ultimo mes antes del origen) es imputado, se **descartan del
score** (ver :func:`filter_imputed_cases`); los meses imputados permanecen
en el entrenamiento de climatologia/regresion con su valor LOCF (<=5 de
>=120 meses de train) y asi queda declarado en la procedencia.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import urllib.request
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from .hindcast import HindcastConfig, HindcastResult, block_bootstrap_skill_ci, crps_skill, rebuild_result, run_hindcast
from .walk_forward import BoolArray, FloatArray, generate_origins

__all__ = [
    "CPC_ONI_URL",
    "GHANA_BBOX",
    "LAT_BANDS",
    "RealPrecipDataset",
    "align_enso",
    "biome_monthly_means",
    "build_real_payload",
    "default_cache_dir",
    "download_cpc_oni",
    "fill_gaps_past_only",
    "filter_imputed_cases",
    "grid_latitudes",
    "load_real_precip",
    "parse_cpc_oni_text",
]

CPC_ONI_URL = "https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt"

#: Bbox de Ghana del catalogo/cache (west, south, east, north), grados.
GHANA_BBOX: tuple[float, float, float, float] = (-3.5, 4.5, 1.5, 11.5)

#: Bandas de latitud [lo, hi) por estrato. Ver docstring del modulo.
LAT_BANDS: tuple[tuple[str, float, float], ...] = (
    ("coastal", -90.0, 6.0),
    ("forest", 6.0, 8.5),
    ("savanna", 8.5, 90.0),
)

#: Triada CPC -> mes central (1-12).
_CPC_TRIAD_MONTH: dict[str, int] = {
    "DJF": 1,
    "JFM": 2,
    "FMA": 3,
    "MAM": 4,
    "AMJ": 5,
    "MJJ": 6,
    "JJA": 7,
    "JAS": 8,
    "ASO": 9,
    "SON": 10,
    "OND": 11,
    "NDJ": 12,
}

#: Valor centinela del fichero CPC para sin dato.
_CPC_MISSING = -90.0


@dataclass(frozen=True)
class RealPrecipDataset:
    """Precipitacion mensual real agregada por banda de latitud.

    ``precip_by_biome`` esta ya relleno de huecos (LOCF solo-pasado);
    ``imputed_by_biome`` marca los meses imputados; ``missing_months`` lista
    los meses sin fichero en la cache (formato ``YYYY-MM``).
    """

    dates: pd.DatetimeIndex
    precip_by_biome: dict[str, FloatArray]
    imputed_by_biome: dict[str, BoolArray]
    missing_months: tuple[str, ...]
    file_sha256: dict[str, str]
    bbox: tuple[float, float, float, float]
    grid_shape: tuple[int, int]
    latitudes: FloatArray


def default_cache_dir() -> Path:
    """Cache CHIRPS por defecto: ``data/raw/chirps/.cache`` en la raiz del repo."""
    return Path(__file__).resolve().parents[2] / "data" / "raw" / "chirps" / ".cache"


def grid_latitudes(bbox: tuple[float, float, float, float], n_rows: int) -> FloatArray:
    """Centros de celda de latitud (descendente, norte a sur) de la rejilla.

    Misma formula que ``data/download/chirps.py::_grid_coords``:
    ``lat[i] = north - (north-south) * (i+0.5)/n_rows``.
    """
    if n_rows < 1:
        raise ValueError(f"grid_latitudes: n_rows debe ser >= 1, recibido {n_rows}")
    _west, south, _east, north = bbox
    lat = north - (north - south) * (np.arange(n_rows, dtype=np.float64) + 0.5) / float(n_rows)
    return lat.astype(np.float64)


def biome_monthly_means(
    grid: np.ndarray[tuple[int, int], np.dtype[np.float64]],
    latitudes: FloatArray,
    bands: Sequence[tuple[str, float, float]] = LAT_BANDS,
) -> dict[str, float]:
    """Media espacial (mm/mes) de una rejilla mensual por banda de latitud.

    Solo celdas finitas cuentan (las filas de mar al sur de la costa son
    NaN en CHIRPS). Una banda sin ninguna celda finita da NaN.
    """
    if grid.ndim != 2:
        raise ValueError(f"biome_monthly_means: se esperaba rejilla 2-D, recibido shape={grid.shape}")
    if len(latitudes) != grid.shape[0]:
        raise ValueError(f"biome_monthly_means: latitudes ({len(latitudes)}) != filas de la rejilla ({grid.shape[0]})")
    means: dict[str, float] = {}
    for name, low, high in bands:
        rows = (latitudes >= low) & (latitudes < high)
        values = grid[rows, :].ravel()
        finite = values[np.isfinite(values)]
        means[name] = float(finite.mean()) if finite.size > 0 else float("nan")
    return means


def fill_gaps_past_only(values: FloatArray) -> tuple[FloatArray, BoolArray]:
    """Rellena NaN con el ultimo valor finito anterior (LOCF solo-pasado).

    Devuelve (serie rellena, mascara de imputados). Un NaN inicial no tiene
    pasado del que copiar: se levanta ``ValueError`` en vez de mirar al
    futuro. Infinitos tambien se rechazan.
    """
    arr = np.asarray(values, dtype=np.float64)
    if arr.ndim != 1 or arr.size == 0:
        raise ValueError(f"fill_gaps_past_only: se esperaba array 1-D no vacio, recibido shape={arr.shape}")
    if bool(np.any(np.isinf(arr))):
        raise ValueError("fill_gaps_past_only: values contiene infinitos")
    filled = arr.copy()
    mask = np.zeros(arr.shape[0], dtype=bool)
    last: float | None = None
    for idx, value in enumerate(arr):
        if np.isnan(value):
            if last is None:
                raise ValueError("fill_gaps_past_only: NaN inicial sin pasado del que copiar (sin fuga no se rellena con el futuro)")
            filled[idx] = last
            mask[idx] = True
        else:
            last = float(value)
    return filled.astype(np.float64), mask.astype(bool)


def parse_cpc_oni_text(text: str) -> pd.DataFrame:
    """Parsea el ``oni.ascii.txt`` de CPC a columnas ``year, month, oni``.

    Cada triada (DJF, JFM, ...) se asigna a su mes central. Lineas no
    numericas (cabecera) y el centinela ``-999.99`` se descartan.
    """
    rows: list[tuple[int, int, float]] = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 4 or parts[0] not in _CPC_TRIAD_MONTH:
            continue
        try:
            year = int(parts[1])
            anomaly = float(parts[3])
        except ValueError:
            continue
        if anomaly <= _CPC_MISSING:
            continue
        rows.append((year, _CPC_TRIAD_MONTH[parts[0]], anomaly))
    frame = pd.DataFrame(rows, columns=["year", "month", "oni"])
    if not frame.empty:
        frame = frame.sort_values(["year", "month"]).reset_index(drop=True)
    return frame


def align_enso(frame: pd.DataFrame, dates: pd.DatetimeIndex) -> FloatArray:
    """Alinea el ONI (year/month) a ``dates``; sin dato para un mes -> error."""
    lookup: dict[tuple[int, int], float] = {}
    years = frame["year"].tolist()
    months = frame["month"].tolist()
    values = frame["oni"].tolist()
    for year, month, value in zip(years, months, values, strict=True):
        number = float(value)
        if np.isfinite(number):
            lookup[(int(year), int(month))] = number
    aligned: list[float] = []
    missing: list[str] = []
    for stamp in dates:
        key = (int(stamp.year), int(stamp.month))
        if key in lookup:
            aligned.append(lookup[key])
        else:
            missing.append(f"{key[0]:04d}-{key[1]:02d}")
    if missing:
        raise ValueError(f"align_enso: sin ONI para {len(missing)} meses (primeros: {missing[:5]})")
    return np.asarray(aligned, dtype=np.float64)


def _sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def _read_cache_bbox(cache_dir: Path) -> tuple[float, float, float, float]:
    meta = cache_dir / "bbox.json"
    if meta.exists():
        try:
            payload = json.loads(meta.read_text(encoding="utf-8"))
            bbox = [float(v) for v in payload["bbox"]]
            if len(bbox) == 4:
                return (bbox[0], bbox[1], bbox[2], bbox[3])
        except (OSError, ValueError, TypeError, KeyError):
            pass
    return GHANA_BBOX


def load_real_precip(cache_dir: Path | str, *, start: str, end: str) -> RealPrecipDataset:
    """Carga la cache CHIRPS entre ``start`` y ``end`` (MS, inclusivo).

    Agrega media espacial por banda de latitud y mes, rellena los meses
    ausentes con LOCF solo-pasado y registra el sha256 de cada ``.npy``.
    """
    cache = Path(cache_dir)
    if not cache.is_dir():
        raise FileNotFoundError(f"load_real_precip: cache CHIRPS no encontrada: {cache}")
    dates = pd.date_range(start=start, end=end, freq="MS")
    if len(dates) == 0:
        raise ValueError("load_real_precip: rango de fechas vacio")
    bbox = _read_cache_bbox(cache)
    file_sha256: dict[str, str] = {}
    missing: list[str] = []
    raw_by_biome: dict[str, list[float]] = {name: [] for name, _lo, _hi in LAT_BANDS}
    shape: tuple[int, int] | None = None
    latitudes: FloatArray | None = None
    for stamp in dates:
        path = cache / f"chirps_monthly_{int(stamp.year):04d}_{int(stamp.month):02d}.npy"
        if not path.exists():
            missing.append(f"{int(stamp.year):04d}-{int(stamp.month):02d}")
            for name in raw_by_biome:
                raw_by_biome[name].append(float("nan"))
            continue
        grid = np.asarray(np.load(path), dtype=np.float64)
        if grid.ndim != 2:
            raise ValueError(f"load_real_precip: {path.name} no es 2-D, shape={grid.shape}")
        if shape is None:
            shape = (int(grid.shape[0]), int(grid.shape[1]))
            latitudes = grid_latitudes(bbox, shape[0])
        elif (int(grid.shape[0]), int(grid.shape[1])) != shape:
            raise ValueError(f"load_real_precip: {path.name} shape={grid.shape} != shape de la cache {shape}")
        assert latitudes is not None
        file_sha256[path.name] = _sha256_file(path)
        means = biome_monthly_means(grid.astype(np.float64), latitudes)
        for name, value in means.items():
            raw_by_biome[name].append(value)
    if shape is None or latitudes is None:
        raise ValueError(f"load_real_precip: sin ficheros .npy en {cache} para el rango pedido")
    precip_by_biome: dict[str, FloatArray] = {}
    imputed_by_biome: dict[str, BoolArray] = {}
    for name, series in raw_by_biome.items():
        filled, mask = fill_gaps_past_only(np.asarray(series, dtype=np.float64))
        precip_by_biome[name] = filled
        imputed_by_biome[name] = mask
    return RealPrecipDataset(
        dates=dates,
        precip_by_biome=precip_by_biome,
        imputed_by_biome=imputed_by_biome,
        missing_months=tuple(missing),
        file_sha256=file_sha256,
        bbox=bbox,
        grid_shape=shape,
        latitudes=latitudes,
    )


def filter_imputed_cases(
    result: HindcastResult,
    dates: pd.DatetimeIndex,
    imputed_by_biome: Mapping[str, BoolArray],
    config: HindcastConfig | None = None,
) -> HindcastResult:
    """Descarta casos con objetivo o predictor imputados y re-agrega el score.

    Un caso se descarta si el mes objetivo esta imputado en su bioma, o si
    el ultimo mes disponible en el origen (``origin - 1`` mes, el que usa el
    modelo como predictor) esta imputado. Ver docstring del modulo.
    """
    imputed_keys: dict[str, set[tuple[int, int]]] = {}
    for biome, mask in imputed_by_biome.items():
        if len(mask) != len(dates):
            raise ValueError(f"filter_imputed_cases[{biome}]: mascara de longitud {len(mask)} != fechas ({len(dates)})")
        imputed_keys[biome] = {(int(d.year), int(d.month)) for d, flag in zip(dates, mask, strict=True) if bool(flag)}
    kept = []
    for case in result.cases:
        bad = imputed_keys.get(case.biome, set())
        predictor = case.origin_date - pd.DateOffset(months=1)
        if (int(case.target_date.year), int(case.target_date.month)) in bad:
            continue
        if (int(predictor.year), int(predictor.month)) in bad:
            continue
        kept.append(case)
    return rebuild_result(kept, config)


def _config_sha256(config: HindcastConfig) -> str:
    """SHA-256 canonico de la config (misma canonizacion que en hindcast.py)."""
    canonical = json.dumps(config.to_dict(), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_real_payload(
    dataset: RealPrecipDataset,
    enso: FloatArray,
    *,
    config: HindcastConfig | None = None,
    enso_is_real: bool,
    enso_provenance: Mapping[str, object] | None = None,
    download_attempt: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """Corre el hindcast sobre datos reales y construye el payload JSON.

    ``source`` es ``"real"`` solo si el ENSO tambien es real
    (``enso_is_real``); con ENSO sintetico de fallback se etiqueta
    ``"real_partial"`` — nunca se declara real puro con una pata sintetica.
    """
    cfg = config if config is not None else HindcastConfig()
    result = run_hindcast(dataset.dates, dataset.precip_by_biome, enso, cfg)
    scored = filter_imputed_cases(result, dataset.dates, dataset.imputed_by_biome, cfg)

    origins = list(generate_origins(len(dataset.dates), min_train=cfg.min_train_months, max_horizon=max(cfg.horizons), step=cfg.origin_step_months))
    all_model = [c.crps_model for c in scored.cases]
    all_clim = [c.crps_clim for c in scored.cases]
    all_years = [c.target_year for c in scored.cases]
    overall_model = float(np.mean(np.asarray(all_model, dtype=np.float64))) if all_model else 0.0
    overall_clim = float(np.mean(np.asarray(all_clim, dtype=np.float64))) if all_clim else 0.0
    overall_low, overall_high = block_bootstrap_skill_ci(all_model, all_clim, all_years, seed=cfg.boot_seed, n_boot=cfg.n_boot) if all_model else (0.0, 0.0)

    rows_per_band = {name: int(np.sum((dataset.latitudes >= low) & (dataset.latitudes < high))) for name, low, high in LAT_BANDS}
    bin_edges = [round(i / 10.0, 2) for i in range(11)]
    payload: dict[str, object] = {
        "source": "real" if enso_is_real else "real_partial",
        "note": (
            "Precipitacion CHIRPS v2.0 mensual real desde la cache local de .npy, agregada por "
            "bandas de latitud (no mascara ecologica de biomas: no existe en el repo; ver "
            "biome_definition). ENSO real (ONI CPC) si source=='real'; si ENSO fuese el sintetico "
            "de fallback, source=='real_partial'. Huecos de cache rellenados por LOCF solo-pasado "
            "y casos con objetivo/predictor imputados excluidos del score (ver provenance.gaps). "
            "La descarga 2019-2024 con download_chirps_monthly fallo (404 del CHC): serie hasta "
            "2018-03, origins expandentes con eval hasta 2018-03 (ver train_eval)."
        ),
        "n_fechas": int(len(dataset.dates)),
        "date_start": dataset.dates[0].strftime("%Y-%m-%d"),
        "date_end": dataset.dates[-1].strftime("%Y-%m-%d"),
        "biomes": [name for name, _lo, _hi in LAT_BANDS],
        "config_sha256": _config_sha256(cfg),
        "config": cfg.to_dict(),
        "provenance": {
            "precip": {
                "product": "CHIRPS v2.0 monthly (Climate Hazards Center, UC Santa Barbara), cache local .npy",
                "source_url": "https://data.chc.ucsb.edu/products/CHIRPS/v2.0/",
                "units": "mm/month (acumulacion mensual del COG mensual CHIRPS v2.0)",
                "bbox": [float(v) for v in dataset.bbox],
                "grid_shape_rows_cols": [int(dataset.grid_shape[0]), int(dataset.grid_shape[1])],
                "lat_centre_first": float(dataset.latitudes[0]),
                "lat_centre_last": float(dataset.latitudes[-1]),
                "n_files": int(len(dataset.file_sha256)),
                "files_sha256": dict(dataset.file_sha256),
            },
            "enso": {"is_real": bool(enso_is_real), **dict(enso_provenance or {})},
            "gaps": {
                "missing_months": list(dataset.missing_months),
                "method": "LOCF solo-pasado (ultimo valor observado; ningun hueco usa datos futuros)",
                "scoring_rule": "casos con objetivo imputado o predictor (origin-1) imputado excluidos del score",
                "n_cases_emitted": int(len(result.cases)),
                "n_cases_scored": int(len(scored.cases)),
                "n_cases_dropped_imputed": int(len(result.cases) - len(scored.cases)),
            },
            "chirps_download_attempt_2019_2024": dict(download_attempt or {}),
        },
        "biome_definition": {
            "type": "bandas de latitud explicitas (sin mascara ecologica de biomas en el repo)",
            "bands": [{"name": name, "lat_min_inclusive": low, "lat_max_exclusive": high, "n_rows": rows_per_band[name]} for name, low, high in LAT_BANDS],
            "note": "Nombres heredados de la fixture sintetica por comparabilidad; son estratos de latitud, no biomas pixel a pixel.",
        },
        "train_eval": {
            "min_train_months": cfg.min_train_months,
            "first_origin_date": dataset.dates[origins[0]].strftime("%Y-%m-%d") if origins else None,
            "last_origin_date": dataset.dates[origins[-1]].strftime("%Y-%m-%d") if origins else None,
            "last_target_date": dataset.dates[min(origins[-1] + max(cfg.horizons) - 1, len(dataset.dates) - 1)].strftime("%Y-%m-%d") if origins else None,
            "n_origins": len(origins),
            "n_cases_scored": len(scored.cases),
            "rule": "train = fechas < origin; eval = fechas >= origin (estricto, sin fuga); sin 2019-2024: origins expandentes con eval hasta 2018-03",
        },
        "overall": {
            "n": len(scored.cases),
            "crps_model": overall_model,
            "crps_clim": overall_clim,
            "skill": crps_skill(overall_model, overall_clim),
            "ci_low": overall_low,
            "ci_high": overall_high,
        },
        "by_biome_horizon": [entry.to_dict() for entry in scored.by_biome_horizon],
        "by_biome_horizon_season": [entry.to_dict() for entry in scored.by_biome_horizon_season],
        "calibration_pit_histogram_10bins": {
            "bin_edges": bin_edges,
            "counts": list(scored.pit_bin_counts),
            "fractions": list(scored.pit_bin_fractions),
            "interpretation": "PIT uniforme = calibracion perfecta; se espera U para infra-dispersion y campana para sobre-dispersion",
        },
        "horizons_months": list(cfg.horizons),
        "skill_definition": "S = 1 - CRPS_model / CRPS_clim",
    }
    return payload


def download_cpc_oni(url: str, out_csv: Path | str) -> dict[str, object]:
    """Descarga el ONI de CPC, lo deja como CSV y devuelve la procedencia."""
    destination = Path(out_csv)
    with urllib.request.urlopen(url, timeout=60) as response:  # noqa: S310 - URL NOAA publica fijada por el contrato
        raw = response.read()
    text = raw.decode("utf-8", errors="replace")
    frame = parse_cpc_oni_text(text)
    if frame.empty:
        raise ValueError(f"download_cpc_oni: {url} no devolvio filas ONI parseables")
    destination.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(destination, index=False)
    year_month = [(int(y), int(m)) for y, m in zip(frame["year"].tolist(), frame["month"].tolist(), strict=True)]
    first_year, first_month = min(year_month)
    last_year, last_month = max(year_month)
    return {
        "url": url,
        "product": "NOAA CPC Oceanic Nino Index (oni.ascii.txt), triadas asignadas a su mes central",
        "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "csv_path": str(destination),
        "csv_sha256": _sha256_file(destination),
        "raw_sha256": hashlib.sha256(raw).hexdigest(),
        "n_rows": int(len(frame)),
        "date_min": f"{first_year:04d}-{first_month:02d}",
        "date_max": f"{last_year:04d}-{last_month:02d}",
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="VAL-001 ronda 2: hindcast con datos reales (cache CHIRPS + ONI CPC)")
    parser.add_argument("--cache-dir", type=Path, default=default_cache_dir())
    parser.add_argument("--oni-csv", type=Path, default=Path(__file__).resolve().parents[2] / "data" / "raw" / "enso" / "oni.csv")
    parser.add_argument("--oni-url", default=CPC_ONI_URL)
    parser.add_argument("--refresh-oni", action="store_true", help="redescargar el ONI aunque exista el CSV")
    parser.add_argument("--start", default="2000-01-01")
    parser.add_argument("--end", default="2018-03-01")
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parents[2] / "models" / "baseline_metrics_real.json")
    args = parser.parse_args(argv)

    if args.refresh_oni or not args.oni_csv.exists():
        enso_provenance = download_cpc_oni(str(args.oni_url), args.oni_csv)
        try:
            enso_provenance["csv_path"] = str(args.oni_csv.resolve().relative_to(Path.cwd().resolve()))
        except ValueError:
            pass
        enso_is_real = True
    else:
        enso_provenance = {
            "url": str(args.oni_url),
            "product": "NOAA CPC Oceanic Nino Index (oni.ascii.txt), triadas asignadas a su mes central",
            "csv_path": str(args.oni_csv),
            "csv_sha256": _sha256_file(args.oni_csv),
            "note": "CSV ya existente, reutilizado sin red (usa --refresh-oni para redescargar)",
        }
        enso_is_real = True

    dataset = load_real_precip(args.cache_dir, start=str(args.start), end=str(args.end))
    onic = pd.read_csv(args.oni_csv)
    enso = align_enso(onic, dataset.dates)
    download_attempt: dict[str, object] = {
        "loader": "mal_data_climate.data.download.chirps.download_chirps_monthly (1981-2024, bbox Ghana)",
        "result": "failed",
        "error": "rasterio.errors.RasterioIOError: HTTP response code: 404 (servidor data.chc.ucsb.edu, ruta COG global_monthly/cogs)",
        "consequence": "sin 2019-2024: serie real 2000-01..2018-03 de la cache, origins expandentes con eval hasta 2018-03",
    }
    payload = build_real_payload(dataset, enso, enso_is_real=enso_is_real, enso_provenance=enso_provenance, download_attempt=download_attempt)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    overall = payload["overall"]
    overall_skill = float(overall.get("skill", 0.0)) if isinstance(overall, dict) else 0.0
    print(f"source={payload['source']} n_fechas={payload['n_fechas']} overall_skill={overall_skill:.4f}")
    print(f"escrito: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
