"""Atlantic Niño dividido en CAN/EAN + barrera primaveral ENSO (CLIMATE-014).

Base científica: Xing et al. (2024), *npj Climate and Atmospheric Science*
7:214 (DOI 10.1038/s41612-024-00762-7), sobre Zhang et al. (2023),
*Science Advances* 9:eadi5507. Hallazgos que motivan el módulo:

- El Atlantic Niño se divide en un tipo **central** (CAN, calentamiento
  centrado ~20°W-15°W) y uno **oriental** (EAN, calentamiento en la cuenca
  oriental y la costa del Golfo de Guinea). El EAN explica >40 % de la
  varianza de la lluvia JJA en zonas costeras del Golfo de Guinea; la
  contribución del CAN allí es despreciable.
- En hindcast de la lluvia de África occidental, EANI+Niño3.4 (r = 0.61)
  supera a ATL3+Niño3.4 (0.51) y a CANI+Niño3.4.

**Definición en el paper vs. este módulo (leer antes de citar un índice).**
Zhang/Xing definen CANI/EANI por EOF, no por cajas:
``EANI = (PC1 + PC3)/√2`` y ``CANI = (PC1 − PC3)/√2`` sobre anomalías SST
del Atlántico tropical (40°W-20°E, 10°S-10°N en Xing et al.), con las PCs
normalizadas por su desviación típica. Este módulo implementa (a) ese
combinador de PCs —:func:`eani_cani_from_pcs`— para PCs ya calculados, y
(b) un **proxy de caja transparente** (``CAN_BOX``/``EAN_BOX``) cuyas cajas
se derivan de los centros descritos en el texto, no de un ajuste al paper.
El proxy NO es el índice PC del paper: su correlación con él en datos
reales se validó en la ronda 2 (mensual +0.78/+0.82; ver referencia 16).
La caja ATL3 sí es la publicada:
20°W-0°, 3°S-3°N (Zebiak 1993, citada por Xing et al.).

**Ronda 2 (validación real, vía A del reviewer):** el módulo estima además
la EOF del Atlántico tropical desde SST
(:func:`estimate_atlantic_nino_eofs`, región 40°W-20°E/10°S-10°N,
ponderación cos(lat), PCs normalizadas y orientadas PC1↔cuenca /
PC3↔dipolo EAN-CAN) y evalúa walk-forward **observado**
(:func:`evaluate_observed_walk_forward`, SST OISST real + precipitación
CHIRPS por bandas vía ``evaluation.real_data`` + ONI real) con modelos
ATL3/EANI/CANI/EANI+CANI —CANI entra como covariable—, reportando el
ΔCRPSS con el signo que salga. La fixture sintética queda como test de
maquinaria etiquetado. Ver ``docs/references/16-eani-cani.md``.

Además, extensión estacional de ENS-001
(``mal_data_climate/ml/enso_scenarios.py``): matrices de transición ENSO
que dependen del mes de origen, con estimación Dirichlet por estación/
mes y validación de filas estocásticas; es la operacionalización de la
barrera de predictibilidad primaveral (la persistencia ENSO decae al
cruzar la primavera boreal). La evaluación walk-forward reutiliza el
CRPS gaussiano de ``mal_data_climate/evaluation/hindcast.py``.

    python -m mal_data_climate.ml.eani_cani --demo
"""

from __future__ import annotations

import argparse
import re
import warnings
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from mal_data_climate.evaluation.hindcast import crps_gaussian, crps_skill
from mal_data_climate.ml.enso_scenarios import classify_enso_phases, validate_transition_matrix

# ---------------------------------------------------------------------------
# Cajas SST
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SSTBox:
    """Caja geográfica (lat/lon en grados; lon en convención −180..180).

    Los bordes son **inclusivos** en ambas coordenadas. La selección
    acepta longitudes en 0..360 (se normalizan a −180..180 al comparar).
    """

    name: str
    lon_min: float
    lon_max: float
    lat_min: float
    lat_max: float

    def __post_init__(self) -> None:
        vals = (self.lon_min, self.lon_max, self.lat_min, self.lat_max)
        if not all(np.isfinite(v) for v in vals):
            raise ValueError(f"bordes de caja no finitos en {self.name!r}: {vals}")
        if not self.lon_min < self.lon_max:
            raise ValueError(f"se requiere lon_min < lon_max en {self.name!r}, recibido ({self.lon_min}, {self.lon_max})")
        if not self.lat_min < self.lat_max:
            raise ValueError(f"se requiere lat_min < lat_max en {self.name!r}, recibido ({self.lat_min}, {self.lat_max})")
        if not (-180.0 <= self.lon_min and self.lon_max <= 180.0):
            raise ValueError(f"longitudes de {self.name!r} fuera de [-180, 180]: ({self.lon_min}, {self.lon_max})")
        if not (-90.0 <= self.lat_min and self.lat_max <= 90.0):
            raise ValueError(f"latitudes de {self.name!r} fuera de [-90, 90]: ({self.lat_min}, {self.lat_max})")


#: ATL3 tal como lo define Xing et al. (2024), siguiendo a Zebiak (1993):
#: media SSTA en 20°W-0°, 3°S-3°N. Esta caja SÍ es la publicada.
ATL3_BOX = SSTBox(name="ATL3", lon_min=-20.0, lon_max=0.0, lat_min=-3.0, lat_max=3.0)

#: Proxy de caja para el CAN. Xing et al. describen el calentamiento CAN
#: «centrado en ~20°W-15°W»; la caja [−25°, −10°]×[−3°, 3°] está centrada
#: en −17.5° (dentro de ese rango) y ensanchada ±7.5° para muestrear el
#: patrón. Decisión documentada, no una caja del paper (ver docstring).
CAN_BOX = SSTBox(name="CAN", lon_min=-25.0, lon_max=-10.0, lat_min=-3.0, lat_max=3.0)

#: Proxy de caja para el EAN: cuenca oriental hasta la costa del Golfo de
#: Guinea (hasta 10°E), misma banda latitudinal que ATL3, [−10°, 10°]×[−3°, 3°].
#: Decisión documentada: el EAN del paper es un patrón EOF costeño, no esta caja.
EAN_BOX = SSTBox(name="EAN", lon_min=-10.0, lon_max=10.0, lat_min=-3.0, lat_max=3.0)

ALL_BOXES: tuple[SSTBox, ...] = (CAN_BOX, EAN_BOX, ATL3_BOX)


def _validate_coords(
    latitudes: Sequence[float] | np.ndarray,
    longitudes: Sequence[float] | np.ndarray,
    *,
    n_lat: int,
    n_lon: int,
) -> tuple[np.ndarray, np.ndarray]:
    lats = np.asarray(latitudes, dtype=float)
    lons = np.asarray(longitudes, dtype=float)
    if lats.ndim != 1 or lons.ndim != 1:
        raise ValueError(f"latitudes/longitudes deben ser 1D, recibido {lats.shape} y {lons.shape}")
    if lats.size != n_lat or lons.size != n_lon:
        raise ValueError(f"coordenadas no coinciden con el campo: {lats.size} lats / {lons.size} lons vs {(n_lat, n_lon)}")
    if not (np.all(np.isfinite(lats)) and np.all(np.isfinite(lons))):
        raise ValueError("latitudes/longitudes contienen valores no finitos")
    return lats, lons


def _normalize_longitudes(lons: np.ndarray) -> np.ndarray:
    return (lons + 180.0) % 360.0 - 180.0


def _box_axis_masks(box: SSTBox, lats: np.ndarray, lons: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    lat_mask = (lats >= box.lat_min) & (lats <= box.lat_max)
    lon_norm = _normalize_longitudes(lons)
    lon_mask = (lon_norm >= box.lon_min) & (lon_norm <= box.lon_max)
    if not np.any(lat_mask) or not np.any(lon_mask):
        raise ValueError(f"la caja {box.name!r} no contiene ningún punto de la retícula ({int(lat_mask.sum())} lat × {int(lon_mask.sum())} lon)")
    return lat_mask, lon_mask


def _box_grid_mask(box: SSTBox, lats: np.ndarray, lons: np.ndarray) -> np.ndarray:
    lat_mask, lon_mask = _box_axis_masks(box, lats, lons)
    grid_mask: np.ndarray = lat_mask[:, None] & lon_mask[None, :]
    return grid_mask


def box_mean_anomaly(
    sst_anomaly: np.ndarray,
    latitudes: Sequence[float] | np.ndarray,
    longitudes: Sequence[float] | np.ndarray,
    box: SSTBox,
) -> np.ndarray:
    """Media por tiempo de un campo de anomalía SST dentro de ``box``.

    ``sst_anomaly``: (tiempo, lat, lon). La media es ponderada por
    ``cos(lat)`` (área) e ignora NaN (p. ej. celdas de tierra dentro de la
    caja EAN); un tiempo con todas las celdas NaN devuelve NaN en ese
    instante. El orden de latitudes/longitudes no importa (retícula
    ascendente o descendente) y las longitudes pueden venir en 0..360.
    """
    arr = np.asarray(sst_anomaly, dtype=float)
    if arr.ndim != 3:
        raise ValueError(f"sst_anomaly debe ser 3D (tiempo, lat, lon), recibido shape {arr.shape}")
    if np.any(np.isinf(arr)):
        raise ValueError("el campo SST contiene infinitos")
    lats, lons = _validate_coords(latitudes, longitudes, n_lat=arr.shape[1], n_lon=arr.shape[2])
    lat_mask, lon_mask = _box_axis_masks(box, lats, lons)
    sub = arr[:, lat_mask, :][:, :, lon_mask]
    weights = np.clip(np.cos(np.radians(lats[lat_mask])), 0.0, None)  # (lat,)
    finite = np.isfinite(sub)
    w = np.where(finite, weights[None, :, None], 0.0)
    denom = w.sum(axis=(1, 2))
    numer = np.where(finite, sub, 0.0)
    numer = (numer * w).sum(axis=(1, 2))
    out = np.full(arr.shape[0], np.nan)
    np.divide(numer, denom, out=out, where=denom > 0)
    return out


# ---------------------------------------------------------------------------
# Anomalías SST respecto a climatología mensual (mismo periodo base)
# ---------------------------------------------------------------------------


def _as_int_array(values: Sequence[int] | np.ndarray, *, name: str) -> np.ndarray:
    arr = np.asarray(values)
    if arr.ndim != 1:
        raise ValueError(f"{name} debe ser 1D, recibido shape {arr.shape}")
    as_float = arr.astype(float)
    if not np.all(np.isfinite(as_float)) or not np.all(as_float == np.round(as_float)):
        raise ValueError(f"{name} deben ser enteros finitos")
    return as_float.astype(np.int64)


def _validate_months_years(months: Sequence[int] | np.ndarray, years: Sequence[int] | np.ndarray, n_time: int) -> tuple[np.ndarray, np.ndarray]:
    m = _as_int_array(months, name="months")
    y = _as_int_array(years, name="years")
    if m.size != n_time or y.size != n_time:
        raise ValueError(f"months/years deben tener longitud {n_time}, recibido {m.size} y {y.size}")
    if m.size and (m.min() < 1 or m.max() > 12):
        raise ValueError(f"months deben estar en [1, 12], recibido rango [{m.min()}, {m.max()}]")
    return m, y


def sst_anomalies(
    sst: np.ndarray,
    months: Sequence[int] | np.ndarray,
    years: Sequence[int] | np.ndarray,
    baseline_years: tuple[int, int],
) -> np.ndarray:
    """Anomalías SST restando la climatología de cada mes calendario.

    La climatología de cada celda y mes se estima solo con los tiempos
    cuyo año está en ``baseline_years`` (inclusive) —el **mismo periodo
    base para todas las cajas**, condición para que EANI/CANI/ATL3 sean
    comparables—. Todo mes presente en la serie debe existir en el
    periodo base; en caso contrario se lanza ValueError (climatología
    indefinida, no rellenada en silencio). NaN de tierra se propagan.
    """
    arr = np.asarray(sst, dtype=float)
    if arr.ndim != 3:
        raise ValueError(f"sst debe ser 3D (tiempo, lat, lon), recibido shape {arr.shape}")
    if np.any(np.isinf(arr)):
        raise ValueError("el campo SST contiene infinitos")
    m, y = _validate_months_years(months, years, arr.shape[0])
    y0, y1 = int(baseline_years[0]), int(baseline_years[1])
    if y0 > y1:
        raise ValueError(f"baseline_years debe cumplir inicio ≤ fin, recibido {baseline_years}")
    in_baseline = (y >= y0) & (y <= y1)
    if not np.any(in_baseline):
        raise ValueError(f"ningún tiempo cae en el periodo base {baseline_years}")
    climatology = np.full((12, arr.shape[1], arr.shape[2]), np.nan)
    for month in range(1, 13):
        sel = in_baseline & (m == month)
        if np.any(m == month) and not np.any(sel):
            raise ValueError(f"el mes {month} está en la serie pero no en el periodo base {baseline_years}: climatología indefinida")
        if np.any(sel):
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)  # celdas todo-NaN → NaN
                climatology[month - 1] = np.nanmean(arr[sel], axis=0)
    anomalies: np.ndarray = arr - climatology[m - 1]
    return anomalies


@dataclass(frozen=True, eq=False)
class AtlanticNinoIndices:
    """Series mensuales EANI/CANI/ATL3 (proxy de caja, °C) — mismo periodo base."""

    eani: np.ndarray
    cani: np.ndarray
    atl3: np.ndarray


def compute_atlantic_nino_indices(
    sst: np.ndarray,
    latitudes: Sequence[float] | np.ndarray,
    longitudes: Sequence[float] | np.ndarray,
    months: Sequence[int] | np.ndarray,
    years: Sequence[int] | np.ndarray,
    baseline_years: tuple[int, int],
) -> AtlanticNinoIndices:
    """EANI/CANI (proxy de caja) y ATL3 desde un campo SST (tiempo, lat, lon).

    Se restan primero las anomalías contra la climatología mensual del
    periodo base común (``baseline_years``) y después se promedia cada
    caja. Las series quedan en °C, sin estandarizar: estandarizar por
    caja ocultaría que el CAN y el EAN tienen amplitudes distintas.
    """
    anom = sst_anomalies(sst, months, years, baseline_years)
    return AtlanticNinoIndices(
        eani=box_mean_anomaly(anom, latitudes, longitudes, EAN_BOX),
        cani=box_mean_anomaly(anom, latitudes, longitudes, CAN_BOX),
        atl3=box_mean_anomaly(anom, latitudes, longitudes, ATL3_BOX),
    )


def eani_cani_from_pcs(pc1: np.ndarray, pc3: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Índices del paper (Zhang 2023 / Xing 2024): ``(PC1 ∓ PC3)/√2``.

    ``EANI = (PC1 + PC3)/√2`` y ``CANI = (PC1 − PC3)/√2``, donde PC1/PC3
    son las componentes principales 1ª y 3ª de la EOF del Atlántico
    tropical **normalizadas por su desviación típica** y con la
    convención de signo de los papers. Las PCs las aporta el llamante
    (p. ej. desde :func:`estimate_atlantic_nino_eofs`); aquí solo se
    aplica el combinador publicado. Devuelve ``(eani, cani)``.
    """
    a = np.asarray(pc1, dtype=float)
    b = np.asarray(pc3, dtype=float)
    if a.shape != b.shape:
        raise ValueError(f"pc1 y pc3 deben tener la misma forma, recibido {a.shape} y {b.shape}")
    if not (np.all(np.isfinite(a)) and np.all(np.isfinite(b))):
        raise ValueError("pc1/pc3 contienen valores no finitos")
    root2 = np.sqrt(2.0)
    return (a + b) / root2, (a - b) / root2


def seasonal_mean(
    series: np.ndarray,
    months: Sequence[int] | np.ndarray,
    years: Sequence[int] | np.ndarray,
    season_months: Sequence[int],
) -> tuple[np.ndarray, np.ndarray]:
    """Media estacional anual: ``(años, valores)`` un valor por año.

    Exige años completos: si un año presente no tiene todos los meses de
    ``season_months``, lanza ValueError en vez de promediar en silencio
    una estación incompleta.
    """
    arr = np.asarray(series, dtype=float)
    if arr.ndim != 1:
        raise ValueError(f"series debe ser 1D, recibido shape {arr.shape}")
    if not np.all(np.isfinite(arr)):
        raise ValueError("series contiene valores no finitos")
    m, y = _validate_months_years(months, years, arr.size)
    season = _as_int_array(np.asarray(season_months), name="season_months")
    if season.size == 0 or np.unique(season).size != season.size or season.min() < 1 or season.max() > 12:
        raise ValueError(f"season_months debe ser una selección no vacía y sin duplicados dentro de [1, 12], recibido {tuple(season.tolist())}")
    years_out = np.unique(y)
    values = np.empty(years_out.size)
    for idx, year in enumerate(years_out):
        sel = (y == year) & np.isin(m, season)
        if int(sel.sum()) != int(season.size):
            raise ValueError(f"año {int(year)} incompleto para la estación {tuple(season.tolist())}: {int(sel.sum())}/{int(season.size)} meses")
        values[idx] = float(np.mean(arr[sel]))
    return years_out, values


# ---------------------------------------------------------------------------
# EOF del Atlántico tropical y EANI/CANI del paper desde SST (ronda 2)
# ---------------------------------------------------------------------------

#: Región Atlántico Niño de Xing et al. (2024) para la EOF: 40°W-20°E, 10°S-10°N.
ATLANTIC_NINO_REGION = SSTBox(name="ATLANTIC_NINO_EOF", lon_min=-40.0, lon_max=20.0, lat_min=-10.0, lat_max=10.0)


@dataclass(frozen=True, eq=False)
class AtlanticNinoEOFs:
    """EOF1/EOF3 del Atlántico tropical y los índices PC del paper.

    ``pc1``/``pc3`` van normalizadas por su desviación típica (como en
    Zhang/Xing) y orientadas: PC1 positivamente correlacionada con la
    media de cuenca (calentamiento = positivo) y el patrón de PC3 con el
    dipolo EAN-CAN (este − oeste positivo), la convención que hace
    ``EANI = (PC1 + PC3)/√2`` oriental y ``CANI = (PC1 − PC3)/√2``
    central. Los patrones son rejillas (lat_región, lon_región) con NaN
    en las celdas no usadas (tierra o no finitas en algún mes).
    """

    pc1: np.ndarray
    pc3: np.ndarray
    eani_eof: np.ndarray
    cani_eof: np.ndarray
    eof1_pattern: np.ndarray
    eof3_pattern: np.ndarray
    variance_fraction_pc1: float
    variance_fraction_pc3: float
    n_cells_used: int
    latitudes: np.ndarray
    longitudes: np.ndarray


def _corr_checked(a: np.ndarray, b: np.ndarray, label: str) -> float:
    if a.size < 3 or float(np.std(a)) == 0.0 or float(np.std(b)) == 0.0:
        raise ValueError(f"correlación indefinida para {label}: serie constante o demasiado corta")
    return float(np.corrcoef(a, b)[0, 1])


def estimate_atlantic_nino_eofs(
    sst_anomaly: np.ndarray,
    latitudes: Sequence[float] | np.ndarray,
    longitudes: Sequence[float] | np.ndarray,
    *,
    region: SSTBox = ATLANTIC_NINO_REGION,
) -> AtlanticNinoEOFs:
    """Estima EOF1/EOF3 por SVD sobre anomalías SST de ``region``.

    ``sst_anomaly``: (tiempo, lat, lon) ya en anomalías (p. ej. de
    :func:`sst_anomalies` con la climatología documentada que elija el
    llamante). Se usan solo las celdas de la región finitas en **todos**
    los tiempos (océano sin huecos), con ponderación de área cos(lat):
    la matriz se escala por √cos(lat) antes de la SVD y los patrones se
    devuelven desponderados. La orientación de signos (ver
    :class:`AtlanticNinoEOFs`) usa solo plantillas geográficas (media de
    cuenca y dipolo EAN−CAN de las cajas), nunca la lluvia: no filtra
    información del objetivo a los índices.
    """
    arr = np.asarray(sst_anomaly, dtype=float)
    if arr.ndim != 3:
        raise ValueError(f"sst_anomaly debe ser 3D (tiempo, lat, lon), recibido shape {arr.shape}")
    if np.any(np.isinf(arr)):
        raise ValueError("el campo de anomalías SST contiene infinitos")
    if arr.shape[0] < 6:
        raise ValueError(f"se necesitan ≥ 6 meses para estimar EOFs, recibido {arr.shape[0]}")
    lats, lons = _validate_coords(latitudes, longitudes, n_lat=arr.shape[1], n_lon=arr.shape[2])
    lat_mask, lon_mask = _box_axis_masks(region, lats, lons)
    sub = arr[:, lat_mask, :][:, :, lon_mask]
    sub_lats = lats[lat_mask]
    sub_lons = lons[lon_mask]
    flat = sub.reshape(sub.shape[0], -1)
    keep = np.all(np.isfinite(flat), axis=0)
    n_used = int(keep.sum())
    if n_used < 10:
        raise ValueError(f"solo {n_used} celdas de la región son finitas en todos los tiempos (< 10): EOF no estimable")
    # Orden row-major (lat, lon) del reshape: cada lat se repite n_lon veces.
    cell_lat = np.repeat(sub_lats, sub_lons.size)
    weights = np.clip(np.cos(np.radians(cell_lat[keep])), 1e-6, None)
    sqrt_w = np.sqrt(weights)
    matrix = flat[:, keep] * sqrt_w[None, :]
    try:
        u, s, vt = np.linalg.svd(matrix, full_matrices=False)
    except np.linalg.LinAlgError as exc:
        raise ValueError(f"la SVD de la EOF falló: {exc}") from exc
    if s.size < 3:
        raise ValueError(f"se necesitan ≥ 3 modos EOF, la matriz solo tiene {s.size}")
    scores = (u * s[None, :]).copy()
    patterns = (vt / sqrt_w[None, :]).copy()
    # Orientación PC1: correlación positiva con la media de cuenca (serie).
    basin_series = (flat[:, keep] * weights[None, :]).sum(axis=1) / float(weights.sum())
    if _corr_checked(scores[:, 0], basin_series, "PC1 vs media de cuenca") < 0.0:
        scores[:, 0] *= -1.0
        patterns[0] *= -1.0
    # Orientación PC3: patrón positivamente correlacionado con dipolo EAN−CAN.
    lon_norm = _normalize_longitudes(sub_lons)
    lat_grid = np.repeat(sub_lats[:, None], sub_lons.size, axis=1)
    east = (lat_grid >= EAN_BOX.lat_min) & (lat_grid <= EAN_BOX.lat_max) & (lon_norm[None, :] >= EAN_BOX.lon_min) & (lon_norm[None, :] <= EAN_BOX.lon_max)
    west = (lat_grid >= CAN_BOX.lat_min) & (lat_grid <= CAN_BOX.lat_max) & (lon_norm[None, :] >= CAN_BOX.lon_min) & (lon_norm[None, :] <= CAN_BOX.lon_max)
    dipole = (east.astype(float) - west.astype(float)).reshape(-1)[keep]
    if _corr_checked(patterns[2], dipole, "patrón PC3 vs dipolo EAN-CAN") < 0.0:
        scores[:, 2] *= -1.0
        patterns[2] *= -1.0
    std1 = float(np.std(scores[:, 0]))
    std3 = float(np.std(scores[:, 2]))
    if std1 <= 0.0 or std3 <= 0.0:
        raise ValueError("PC1 o PC3 tienen varianza cero: EOF degenerada")
    pc1 = scores[:, 0] / std1
    pc3 = scores[:, 2] / std3
    eani_eof, cani_eof = eani_cani_from_pcs(pc1, pc3)
    total_var = float(np.sum(s**2))
    if total_var <= 0.0:
        raise ValueError("varianza total cero en la región: EOF degenerada")

    def _pattern_grid(mode: int) -> np.ndarray:
        grid = np.full(sub.shape[1:], np.nan)
        flat_grid = grid.reshape(-1)
        flat_grid[keep] = patterns[mode]
        return grid

    return AtlanticNinoEOFs(
        pc1=pc1,
        pc3=pc3,
        eani_eof=eani_eof,
        cani_eof=cani_eof,
        eof1_pattern=_pattern_grid(0),
        eof3_pattern=_pattern_grid(2),
        variance_fraction_pc1=float(s[0] ** 2 / total_var),
        variance_fraction_pc3=float(s[2] ** 2 / total_var),
        n_cells_used=n_used,
        latitudes=sub_lats,
        longitudes=sub_lons,
    )


# ---------------------------------------------------------------------------
# Matriz de transición ENSO estacional / con barrera primaveral (ext. ENS-001)
# ---------------------------------------------------------------------------

#: Meses de origen de la ventana de barrera primaveral boreal (MAM clásico).
#: La clave es el mes de la fase en t (origen de la transición t → t+1):
#: las transiciones que *salen* de MAM son las que cruzan la barrera.
SPRING_BARRIER_MONTHS: tuple[int, ...] = (3, 4, 5)

#: Etiquetas de régimen de la agrupación en dos estaciones.
BARRIER_LABEL = "spring_barrier_MAM"
NON_BARRIER_LABEL = "rest_of_year"


def _as_phase_codes(phases: Sequence[int] | np.ndarray) -> np.ndarray:
    arr = np.asarray(phases)
    if arr.ndim != 1:
        raise ValueError(f"phases debe ser 1D, recibido shape {arr.shape}")
    as_float = arr.astype(float)
    if not np.all(np.isfinite(as_float)) or not np.all(as_float == np.round(as_float)):
        raise ValueError("los códigos de fase deben ser enteros finitos")
    codes = as_float.astype(np.int64)
    if codes.size and (codes.min() < 0 or codes.max() > 2):
        raise ValueError(f"los códigos de fase deben estar en [0, 2] (La Niña/Neutral/El Niño), recibido rango [{codes.min()}, {codes.max()}]")
    return codes


def _dirichlet_matrix(counts: np.ndarray, alpha: float) -> np.ndarray:
    smoothed = counts + alpha
    probs = smoothed / smoothed.sum(axis=1, keepdims=True)
    return validate_transition_matrix(probs)


def _transition_counts(phases: np.ndarray, pair_mask: np.ndarray) -> np.ndarray:
    """Conteos 3×3 de los pares (t, t+1) seleccionados por ``pair_mask``."""
    src = phases[:-1][pair_mask]
    dst = phases[1:][pair_mask]
    flat = src * 3 + dst
    return np.bincount(flat, minlength=9).reshape(3, 3).astype(float)


def _validate_transition_inputs(
    phases: Sequence[int] | np.ndarray,
    months: Sequence[int] | np.ndarray,
    alpha: float,
) -> tuple[np.ndarray, np.ndarray]:
    if not np.isfinite(alpha) or alpha <= 0:
        raise ValueError(f"alpha (pseudoconteo Dirichlet) debe ser > 0, recibido {alpha}")
    codes = _as_phase_codes(phases)
    if codes.size < 2:
        raise ValueError("se necesitan al menos 2 fases para contar una transición")
    m = _as_int_array(months, name="months")
    if m.size != codes.size:
        raise ValueError(f"months debe tener longitud {codes.size}, recibido {m.size}")
    if m.min() < 1 or m.max() > 12:
        raise ValueError(f"months deben estar en [1, 12], recibido rango [{m.min()}, {m.max()}]")
    return codes, m


def estimate_monthly_transition_matrices(
    phases: Sequence[int] | np.ndarray,
    months: Sequence[int] | np.ndarray,
    *,
    alpha: float = 1.0,
) -> np.ndarray:
    """P(fase_{t+1}|fase_t) por mes de origen: array (12, 3, 3), índice 0 = enero.

    Solo cuentan los pares consecutivos (t, t+1) cuyo mes en t es el mes
    de la fila —nunca se encadenan estaciones no consecutivas—. Cada mes
    aplica su propio suavizado Dirichlet (``alpha`` por celda); un mes
    sin transiciones observadas queda uniforme (1/3 por fila). Todas las
    filas se validan como estocásticas vía ENS-001.
    """
    codes, m = _validate_transition_inputs(phases, months, alpha)
    origin_months = m[:-1]
    matrices = np.empty((12, 3, 3))
    for month in range(1, 13):
        counts = _transition_counts(codes, origin_months == month)
        matrices[month - 1] = _dirichlet_matrix(counts, alpha)
    validated = validate_transition_matrices(matrices)
    assert isinstance(validated, np.ndarray)
    return validated


def estimate_barrier_transition_matrices(
    phases: Sequence[int] | np.ndarray,
    months: Sequence[int] | np.ndarray,
    *,
    alpha: float = 1.0,
    barrier_months: Sequence[int] = SPRING_BARRIER_MONTHS,
) -> dict[str, np.ndarray]:
    """Dos regímenes: transiciones que salen de la barrera primaveral vs. resto.

    Devuelve ``{BARRIER_LABEL: matriz, NON_BARRIER_LABEL: matriz}`` con
    suavizado Dirichlet independiente por régimen. Comparar ambas caza
    el efecto de la barrera: persistencia (diagonal) menor en el régimen
    de barrera que en el resto del año.
    """
    codes, m = _validate_transition_inputs(phases, months, alpha)
    barrier = _as_int_array(np.asarray(barrier_months), name="barrier_months")
    if barrier.size == 0 or np.unique(barrier).size != barrier.size or barrier.min() < 1 or barrier.max() > 12:
        raise ValueError(f"barrier_months debe ser una selección no vacía y sin duplicados dentro de [1, 12], recibido {tuple(barrier.tolist())}")
    in_barrier = np.isin(m[:-1], barrier)
    result = {
        BARRIER_LABEL: _dirichlet_matrix(_transition_counts(codes, in_barrier), alpha),
        NON_BARRIER_LABEL: _dirichlet_matrix(_transition_counts(codes, ~in_barrier), alpha),
    }
    validate_transition_matrices(result)
    return result


def validate_transition_matrices(
    matrices: np.ndarray | Mapping[str, np.ndarray],
) -> np.ndarray | dict[str, np.ndarray]:
    """Valida que cada matriz 3×3 sea estocástica (filas ≥ 0 que suman 1).

    Acepta un array (…, 3, 3) —p. ej. las (12, 3, 3) mensuales— o un
    mapping etiqueta → matriz, y devuelve una copia validada del mismo
    tipo. Reutiliza ``validate_transition_matrix`` de ENS-001.
    """
    if isinstance(matrices, Mapping):
        if not matrices:
            raise ValueError("se necesita al menos una matriz que validar")
        return {str(label): validate_transition_matrix(mat) for label, mat in matrices.items()}
    arr = np.asarray(matrices, dtype=float)
    if arr.ndim < 2 or arr.shape[-2:] != (3, 3):
        raise ValueError(f"las matrices deben terminar en (3, 3), recibido shape {arr.shape}")
    out = arr.copy()
    for idx in np.ndindex(arr.shape[:-2]):
        out[idx] = validate_transition_matrix(arr[idx])
    return out


# ---------------------------------------------------------------------------
# Fixture sintética etiquetada: SST con señal EAN construida + lluvia JJAS
# ---------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class SyntheticAtlanticFixture:
    """Datos inventados y etiquetados para demo/tests (NO observaciones).

    La señal es deliberada: cada año tiene latentes independientes
    EAN/CAN/Niño3.4; la SST de la caja EAN lleva el latente EAN (con peso
    estacional máximo en MJ), la del CAN el latente CAN, y la lluvia JJAS
    sur/costa responde sobre todo al latente EAN (+ Niño3.4 débil + ruido).
    ATL3, al mezclar ambas cajas, diluye la señal EAN —exactamente el
    fenómeno de Xing et al.—, así que el walk-forward debe preferir
    EANI+Niño3.4 si la maquinaria funciona.
    """

    sst: np.ndarray  # (tiempo, lat, lon) mensual, °C
    latitudes: np.ndarray
    longitudes: np.ndarray
    months: np.ndarray
    years: np.ndarray
    nino34: np.ndarray  # mensual, índice sintético
    rainfall_jjas: np.ndarray  # anual (mm), respuesta construida
    annual_years: np.ndarray
    latent_eani: np.ndarray  # latente anual usado para construir (etiqueta)
    latent_cani: np.ndarray
    latent_nino34: np.ndarray


# Peso estacional (ene..dic) con el que el latente atlántico anual aparece en la SST.
_ATLANTIC_SEASON_WEIGHT = np.array([0.35, 0.45, 0.55, 0.75, 1.0, 1.0, 0.95, 0.85, 0.65, 0.45, 0.35, 0.35])
# Peso estacional del latente ENSO en el Niño3.4 sintético.
_ENSO_SEASON_WEIGHT = np.array([1.0, 0.9, 0.7, 0.6, 0.8, 0.9, 0.9, 0.85, 0.9, 1.0, 1.0, 1.0])

#: Coeficientes con los que se construye la lluvia JJAS sintética
#: (mm por unidad de latente): el EAN explica 20²/(20²+8²+22²) ≈ 42 % de
#: la varianza, en la línea del >40 % costero de Xing et al.
_RAIN_COEF_EANI = 20.0
_RAIN_COEF_NINO34 = 8.0
_RAIN_NOISE_SD = 22.0
_RAIN_MEAN_MM = 160.0


def make_synthetic_atlantic_fixture(
    n_years: int = 40,
    *,
    seed: int = 42,
    start_year: int = 1981,
) -> SyntheticAtlanticFixture:
    """Genera la fixture sintética (determinista para ``seed`` dada)."""
    if n_years < 10:
        raise ValueError(f"n_years debe ser ≥ 10 para tener walk-forward, recibido {n_years}")
    rng = np.random.default_rng(seed)
    annual_years = start_year + np.arange(n_years)
    latent_eani = rng.normal(0.0, 1.0, n_years)
    latent_cani = rng.normal(0.0, 1.0, n_years)
    latent_nino34 = rng.normal(0.0, 1.0, n_years)
    rainfall_noise = rng.normal(0.0, _RAIN_NOISE_SD, n_years)

    latitudes = np.arange(-6.0, 7.0, 1.0)
    longitudes = np.arange(-30.0, 15.1, 2.5)
    n_lat, n_lon = latitudes.size, longitudes.size

    months = np.tile(np.arange(1, 13), n_years)
    years = np.repeat(annual_years, 12)
    year_idx = np.repeat(np.arange(n_years), 12)
    n_time = 12 * n_years

    # Climatología SST inventada: ciclo anual + gradientes suaves.
    month_phase = np.sin(2.0 * np.pi * (np.arange(1, 13) - 3) / 12.0)
    clim = 26.5 + 1.3 * month_phase[:, None, None] - 0.18 * np.abs(latitudes)[None, :, None] + 0.02 * longitudes[None, None, :]
    clim_full = np.broadcast_to(clim, (12, n_lat, n_lon))

    ean_mask = _box_grid_mask(EAN_BOX, latitudes, longitudes)
    can_mask = _box_grid_mask(CAN_BOX, latitudes, longitudes) & ~ean_mask  # sin solape en la *construcción*
    atl_w = _ATLANTIC_SEASON_WEIGHT[months - 1]
    ean_signal = (latent_eani[year_idx] * atl_w + rng.normal(0.0, 0.22, n_time))[:, None, None] * ean_mask[None, :, :]
    can_signal = (latent_cani[year_idx] * atl_w + rng.normal(0.0, 0.22, n_time))[:, None, None] * can_mask[None, :, :]

    sst = clim_full[months - 1] + ean_signal + can_signal + rng.normal(0.0, 0.12, (n_time, n_lat, n_lon))
    nino34 = latent_nino34[year_idx] * _ENSO_SEASON_WEIGHT[months - 1] + rng.normal(0.0, 0.30, n_time)

    rainfall = _RAIN_MEAN_MM + _RAIN_COEF_EANI * latent_eani + _RAIN_COEF_NINO34 * latent_nino34 + rainfall_noise
    rainfall = np.clip(rainfall, 10.0, None)

    return SyntheticAtlanticFixture(
        sst=np.asarray(sst, dtype=float),
        latitudes=latitudes,
        longitudes=longitudes,
        months=months.astype(np.int64),
        years=years.astype(np.int64),
        nino34=np.asarray(nino34, dtype=float),
        rainfall_jjas=np.asarray(rainfall, dtype=float),
        annual_years=annual_years.astype(np.int64),
        latent_eani=latent_eani,
        latent_cani=latent_cani,
        latent_nino34=latent_nino34,
    )


# ---------------------------------------------------------------------------
# Walk-forward gaussiano: [EANI + Niño3.4] vs [ATL3 + Niño3.4] vs climatología
# ---------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class WalkForwardComparison:
    """CRPS walk-forward (expansivo) por año de test y sus medias.

    ``crps_*_by_year`` alinean con ``test_years``/``observations``;
    ``delta_crpps = CRPSS([EANI+Niño3.4]) − CRPSS([ATL3+Niño3.4])`` frente
    a la misma climatología: > +0.02 sería la mejora que pide el backlog
    (en datos reales, no en esta fixture construida con señal EAN).
    """

    test_years: np.ndarray
    observations: np.ndarray
    mu_eani_nino34: np.ndarray
    mu_atl3_nino34: np.ndarray
    crps_eani_nino34_by_year: np.ndarray
    crps_atl3_nino34_by_year: np.ndarray
    crps_climatology_by_year: np.ndarray
    crps_eani_nino34: float
    crps_atl3_nino34: float
    crps_climatology: float
    crpss_eani_nino34: float
    crpss_atl3_nino34: float
    delta_crpps: float


def _fit_gaussian_ols(
    x_train: np.ndarray,
    y_train: np.ndarray,
    x_test: np.ndarray,
) -> tuple[float, float]:
    """OLS con intercepto; devuelve (mu_test, sigma_residuo_train)."""
    n, k = x_train.shape
    design = np.column_stack([np.ones(n), x_train])
    coef, *_ = np.linalg.lstsq(design, y_train, rcond=None)
    resid = y_train - design @ coef
    dof = n - (k + 1)
    if dof > 0:
        sigma = float(np.sqrt(np.sum(resid**2) / dof))
    elif n > 1:
        sigma = float(np.std(resid, ddof=1))
    else:
        sigma = 0.0
    if not np.isfinite(sigma) or sigma <= 0.0:
        sigma = float(np.std(y_train, ddof=1)) if n > 1 else 0.0
    mu = float(np.concatenate([[1.0], np.asarray(x_test, dtype=float)]) @ coef)
    return mu, sigma


def _climatology_gaussian(y_train: np.ndarray) -> tuple[float, float]:
    mu = float(np.mean(y_train))
    sigma = float(np.std(y_train, ddof=1)) if y_train.size > 1 else 0.0
    return mu, sigma


def _build_comparison(
    test_years: np.ndarray,
    observations: np.ndarray,
    mu_eani: np.ndarray,
    mu_atl3: np.ndarray,
    crps_eani: np.ndarray,
    crps_atl3: np.ndarray,
    crps_clim: np.ndarray,
) -> WalkForwardComparison:
    mean_eani = float(np.mean(crps_eani))
    mean_atl3 = float(np.mean(crps_atl3))
    mean_clim = float(np.mean(crps_clim))
    crpss_eani = crps_skill(mean_eani, mean_clim)
    crpss_atl3 = crps_skill(mean_atl3, mean_clim)
    return WalkForwardComparison(
        test_years=np.asarray(test_years),
        observations=np.asarray(observations, dtype=float),
        mu_eani_nino34=np.asarray(mu_eani, dtype=float),
        mu_atl3_nino34=np.asarray(mu_atl3, dtype=float),
        crps_eani_nino34_by_year=np.asarray(crps_eani, dtype=float),
        crps_atl3_nino34_by_year=np.asarray(crps_atl3, dtype=float),
        crps_climatology_by_year=np.asarray(crps_clim, dtype=float),
        crps_eani_nino34=mean_eani,
        crps_atl3_nino34=mean_atl3,
        crps_climatology=mean_clim,
        crpss_eani_nino34=float(crpss_eani),
        crpss_atl3_nino34=float(crpss_atl3),
        delta_crpps=float(crpss_eani - crpss_atl3),
    )


def _validate_annual(
    years: np.ndarray,
    labels: Mapping[str, np.ndarray],
    min_train_years: int,
) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    y = _as_int_array(years, name="years")
    if y.size < 2 or np.any(np.diff(y) <= 0):
        raise ValueError("years debe ser estrictamente creciente")
    if min_train_years < 6:
        raise ValueError(f"min_train_years debe ser ≥ 6 (3 parámetros + margen), recibido {min_train_years}")
    if min_train_years >= y.size:
        raise ValueError(f"min_train_years ({min_train_years}) debe ser < n años ({y.size})")
    out: dict[str, np.ndarray] = {}
    for label, values in labels.items():
        arr = np.asarray(values, dtype=float)
        if arr.ndim != 1 or arr.size != y.size:
            raise ValueError(f"{label} debe ser 1D de longitud {y.size}, recibido shape {arr.shape}")
        if not np.all(np.isfinite(arr)):
            raise ValueError(f"{label} contiene valores no finitos")
        out[label] = arr
    return y, out


def evaluate_walk_forward(
    years: np.ndarray,
    target_jjas: np.ndarray,
    eani_mj: np.ndarray,
    atl3_mj: np.ndarray,
    nino34_mj: np.ndarray,
    *,
    min_train_years: int = 15,
) -> WalkForwardComparison:
    """Walk-forward expansivo anual con pronóstico gaussiano por modelo.

    Para cada año de test Y se ajusta OLS (intercepto + predictor +
    Niño3.4) solo con años < Y y se emite N(mu, sigma_residuos); la
    climatología es N(media, desv.) de la lluvia de entrenamiento. El
    CRPS es el gaussiano cerrado de ``evaluation.hindcast`` —la misma
    maquinaria del hindcast del repo—, sin ensambles Monte Carlo.

    Ojo (fuga): los predictores anuales llegan ya calculados; su
    ausencia de futuro depende del llamante. Para el camino con
    climatología SST expansiva por split usar
    :func:`evaluate_observed_walk_forward`, que la recomputa dentro.
    """
    y_years, cols = _validate_annual(
        years,
        {"target_jjas": target_jjas, "eani_mj": eani_mj, "atl3_mj": atl3_mj, "nino34_mj": nino34_mj},
        min_train_years,
    )
    target = cols["target_jjas"]
    n = y_years.size
    n_test = n - min_train_years
    obs = np.empty(n_test)
    mu_e = np.empty(n_test)
    mu_a = np.empty(n_test)
    crps_e = np.empty(n_test)
    crps_a = np.empty(n_test)
    crps_c = np.empty(n_test)
    for row, test_idx in enumerate(range(min_train_years, n)):
        y_train = target[:test_idx]
        obs[row] = target[test_idx]
        for pred_col, mus, crpss in (
            ("eani_mj", mu_e, crps_e),
            ("atl3_mj", mu_a, crps_a),
        ):
            x_train = np.column_stack([cols[pred_col][:test_idx], cols["nino34_mj"][:test_idx]])
            x_test = np.array([cols[pred_col][test_idx], cols["nino34_mj"][test_idx]])
            mu, sigma = _fit_gaussian_ols(x_train, y_train, x_test)
            mus[row] = mu
            crpss[row] = crps_gaussian(float(obs[row]), mu, sigma)
        clim_mu, clim_sigma = _climatology_gaussian(y_train)
        crps_c[row] = crps_gaussian(float(obs[row]), clim_mu, clim_sigma)
    return _build_comparison(y_years[min_train_years:], obs, mu_e, mu_a, crps_e, crps_a, crps_c)


@dataclass(frozen=True, eq=False)
class MultiModelWalkForwardComparison:
    """CRPS walk-forward expansivo para N modelos contra una referencia.

    ``crpss_by_model[m]`` es 1 − CRPS(m)/CRPS(climatología) y
    ``delta_crpps_vs_reference[m]`` = CRPSS(m) − CRPSS(referencia):
    positivo = el modelo bate a la referencia en el periodo de test.
    """

    test_years: np.ndarray
    observations: np.ndarray
    model_names: tuple[str, ...]
    reference_model: str
    mu_by_model: dict[str, np.ndarray]
    crps_by_model: dict[str, np.ndarray]
    crps_climatology_by_year: np.ndarray
    crps_climatology: float
    crps_by_model_mean: dict[str, float]
    crpss_by_model: dict[str, float]
    delta_crpps_vs_reference: dict[str, float]


def _build_multi_comparison(
    test_years: np.ndarray,
    observations: np.ndarray,
    mu_by_model: dict[str, np.ndarray],
    crps_by_model: dict[str, np.ndarray],
    crps_clim: np.ndarray,
    reference_model: str,
) -> MultiModelWalkForwardComparison:
    if crps_clim.size == 0:
        raise ValueError("sin años de test: no hay CRPS que agregar")
    mean_clim = float(np.mean(crps_clim))
    means = {name: float(np.mean(values)) for name, values in crps_by_model.items()}
    crpss = {name: float(crps_skill(means[name], mean_clim)) for name in crps_by_model}
    delta = {name: float(crpss[name] - crpss[reference_model]) for name in crps_by_model}
    return MultiModelWalkForwardComparison(
        test_years=np.asarray(test_years),
        observations=np.asarray(observations, dtype=float),
        model_names=tuple(mu_by_model.keys()),
        reference_model=reference_model,
        mu_by_model=mu_by_model,
        crps_by_model=crps_by_model,
        crps_climatology_by_year=np.asarray(crps_clim, dtype=float),
        crps_climatology=mean_clim,
        crps_by_model_mean=means,
        crpss_by_model=crpss,
        delta_crpps_vs_reference=delta,
    )


def evaluate_walk_forward_models(
    years: np.ndarray,
    target: np.ndarray,
    predictors: Mapping[str, np.ndarray],
    *,
    reference_model: str,
    min_train_years: int = 8,
) -> MultiModelWalkForwardComparison:
    """Walk-forward expansivo con OLS gaussiano para varios modelos.

    ``predictors``: nombre → covariables anuales ``(n,)`` o ``(n, k)``
    (sin intercepto; lo añade el ajuste). Cada modelo se ajusta solo con
    años < Y y emite N(mu, sigma_residuos); la referencia es uno de los
    propios modelos (p. ej. ``atl3_nino34``) y los Δ se dan contra ella
    y contra la climatología común. Como en :func:`evaluate_walk_forward`,
    los predictores deben llegar calculados sin futuro.
    """
    y_years, cols = _validate_annual(years, {"target": target}, min_train_years)
    y_target = cols["target"]
    if not predictors:
        raise ValueError("predictors no puede estar vacío")
    if reference_model not in predictors:
        raise ValueError(f"reference_model={reference_model!r} no está en predictors {sorted(predictors)}")
    pred_sets: dict[str, np.ndarray] = {}
    for name, values in predictors.items():
        arr = np.asarray(values, dtype=float)
        if arr.ndim == 1:
            arr = arr.reshape(-1, 1)
        if arr.ndim != 2 or arr.shape[0] != y_years.size or arr.shape[1] < 1:
            raise ValueError(f"predictor {name!r} debe ser (n,) o (n,k) con n={y_years.size} y k>=1, recibido shape {arr.shape}")
        if not np.all(np.isfinite(arr)):
            raise ValueError(f"predictor {name!r} contiene valores no finitos")
        pred_sets[str(name)] = arr
    n = y_years.size
    n_test = n - min_train_years
    obs = np.empty(n_test)
    mu_by: dict[str, np.ndarray] = {name: np.empty(n_test) for name in pred_sets}
    crps_by: dict[str, np.ndarray] = {name: np.empty(n_test) for name in pred_sets}
    crps_c = np.empty(n_test)
    for row, test_idx in enumerate(range(min_train_years, n)):
        y_train = y_target[:test_idx]
        obs[row] = y_target[test_idx]
        for name, design_all in pred_sets.items():
            mu, sigma = _fit_gaussian_ols(design_all[:test_idx], y_train, design_all[test_idx])
            mu_by[name][row] = mu
            crps_by[name][row] = crps_gaussian(float(obs[row]), mu, sigma)
        clim_mu, clim_sigma = _climatology_gaussian(y_train)
        crps_c[row] = crps_gaussian(float(obs[row]), clim_mu, clim_sigma)
    return _build_multi_comparison(y_years[min_train_years:], obs, mu_by, crps_by, crps_c, reference_model)


def evaluate_synthetic_walk_forward(
    fixture: SyntheticAtlanticFixture | None = None,
    *,
    min_train_years: int = 15,
) -> WalkForwardComparison:
    """Walk-forward sobre la fixture, recomputando anomalías por split.

    En cada split la climatología SST se estima solo con años < Y
    (periodo base expansivo), de modo que ni la regresión ni las
    anomalías ven el futuro. Predictores: medias MJ (mayo-junio) de
    EANI/ATL3 y Niño3.4; predictando: lluvia JJAS (junio-septiembre).
    """
    fx = fixture if fixture is not None else make_synthetic_atlantic_fixture()
    if fx.sst.shape[0] != fx.months.size or fx.years.size != fx.months.size:
        raise ValueError("fixture inconsistente: sst/meses/años no alinean")
    if fx.rainfall_jjas.size != fx.annual_years.size:
        raise ValueError("fixture inconsistente: lluvia JJAS no alineada con annual_years")
    if min_train_years < 6 or min_train_years >= fx.annual_years.size:
        raise ValueError(f"min_train_years debe estar en [6, {fx.annual_years.size}), recibido {min_train_years}")

    n_test = fx.annual_years.size - min_train_years
    obs = np.empty(n_test)
    mu_e = np.empty(n_test)
    mu_a = np.empty(n_test)
    crps_e = np.empty(n_test)
    crps_a = np.empty(n_test)
    crps_c = np.empty(n_test)
    for row, test_idx in enumerate(range(min_train_years, fx.annual_years.size)):
        test_year = int(fx.annual_years[test_idx])
        indices = compute_atlantic_nino_indices(
            fx.sst,
            fx.latitudes,
            fx.longitudes,
            fx.months,
            fx.years,
            baseline_years=(int(fx.annual_years[0]), test_year - 1),
        )
        ann_years, eani_mj = seasonal_mean(indices.eani, fx.months, fx.years, (5, 6))
        _, atl3_mj = seasonal_mean(indices.atl3, fx.months, fx.years, (5, 6))
        _, nino_mj = seasonal_mean(fx.nino34, fx.months, fx.years, (5, 6))
        if not np.array_equal(ann_years, fx.annual_years):
            raise ValueError("años anuales de los predictores no coinciden con la fixture")
        y_train = fx.rainfall_jjas[:test_idx]
        obs[row] = fx.rainfall_jjas[test_idx]
        for pred_mj, mus, crpss in ((eani_mj, mu_e, crps_e), (atl3_mj, mu_a, crps_a)):
            x_train = np.column_stack([pred_mj[:test_idx], nino_mj[:test_idx]])
            x_test = np.array([pred_mj[test_idx], nino_mj[test_idx]])
            mu, sigma = _fit_gaussian_ols(x_train, y_train, x_test)
            mus[row] = mu
            crpss[row] = crps_gaussian(float(obs[row]), mu, sigma)
        clim_mu, clim_sigma = _climatology_gaussian(y_train)
        crps_c[row] = crps_gaussian(float(obs[row]), clim_mu, clim_sigma)
    return _build_comparison(fx.annual_years[min_train_years:], obs, mu_e, mu_a, crps_e, crps_a, crps_c)


# ---------------------------------------------------------------------------
# Datos reales: SST OISST mensual + walk-forward JJAS observado por bandas
# ---------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class MonthlySST:
    """SST mensual real (tiempo, lat, lon) en °C, tierra como NaN."""

    sst: np.ndarray
    latitudes: np.ndarray
    longitudes: np.ndarray
    months: np.ndarray
    years: np.ndarray


#: Directorio local de la SST OISST (fuera de git), relativo a la raíz del repo.
_OISST_REL_DIR = Path("data") / "raw" / "sst"

#: Patrón de nombres de los subsets OISST guardados localmente.
_OISST_GLOB = "oisst_v21_monthly_atlantic_*.nc"

#: Nombre histórico del subset 1982-2020 (compatibilidad si no hay otros).
_LEGACY_OISST_NAME = "oisst_v21_monthly_atlantic_40W20E_10S10N_1982-2020.nc"


def _oistt_end_year(path: Path) -> int:
    """Año final del rango ``AAAA-BBBB`` del nombre; −1 si no es parseable."""
    match = re.search(r"_(\d{4})-(\d{4})\.nc$", path.name)
    return int(match.group(2)) if match else -1


def latest_oistt_file(sst_dir: Path | str) -> Path | None:
    """Subset OISST más reciente de ``sst_dir`` (por año final del nombre).

    ``..._1982-2024.nc`` gana a ``..._1982-2020.nc``: ampliar el periodo es
    dejar un subset más largo en el directorio. Nombres sin rango
    parseable quedan detrás. Devuelve ``None`` si no hay ningún ``.nc``.
    """
    candidates = sorted(Path(sst_dir).glob(_OISST_GLOB))
    if not candidates:
        return None
    return max(candidates, key=lambda p: (_oistt_end_year(p), p.name))


def default_oistt_path(root: Path | str | None = None) -> Path:
    """Ruta OISST por defecto: el subset más reciente de ``data/raw/sst/``.

    Sin subsets en el directorio devuelve el nombre histórico 1982-2020
    (compatibilidad con instalaciones que solo tienen el fichero antiguo).
    """
    base = Path(__file__).resolve().parents[2] if root is None else Path(root)
    sst_dir = base / _OISST_REL_DIR
    latest = latest_oistt_file(sst_dir)
    return latest if latest is not None else sst_dir / _LEGACY_OISST_NAME


def load_oistt_monthly(path: Path | str | None = None) -> MonthlySST:
    """Lee un NetCDF mensual OISST (variable ``sst``, dims time/lat/lon).

    Acepta el subset NCSS de PSL o el fichero global; ``path=None`` usa el
    subset más reciente de ``data/raw/sst/`` (:func:`default_oistt_path`),
    de modo que un fichero ampliado (p. ej. hasta 2024) se usa sin tocar
    código. Los rellenos de tierra quedan NaN (decodificación CF de
    xarray) y cualquier valor fuera de [-5, 50] °C (rellenos sin
    decodificar) también se vuelve NaN: la validación de rangos de la
    variable es [-3, 45]. Las longitudes se conservan tal cual vengan
    (0..360 en OISST); las cajas ya normalizan al comparar. ``xarray`` se
    importa tarde para que la maquinaria sintética no dependa de él.
    """
    import xarray as xr

    target = Path(path) if path is not None else default_oistt_path()
    if not target.is_file():
        raise FileNotFoundError(f"load_oistt_monthly: no existe el fichero SST: {target}")
    with xr.open_dataset(target) as ds:
        if "sst" not in ds:
            raise ValueError(f"load_oistt_monthly: {target} no contiene la variable 'sst' (tiene {sorted(str(v) for v in ds.variables)})")
        var = ds["sst"]
        if tuple(str(d) for d in var.dims) != ("time", "lat", "lon"):
            raise ValueError(f"load_oistt_monthly: 'sst' debe tener dims (time, lat, lon), recibido {var.dims}")
        sst = np.array(var.to_numpy(), dtype=float)
        latitudes = np.array(ds["lat"].to_numpy(), dtype=float)
        longitudes = np.array(ds["lon"].to_numpy(), dtype=float)
        times = np.array(ds["time"].to_numpy())
    if times.dtype.kind != "M":
        raise ValueError(f"load_oistt_monthly: la coordenada time no es datetime64 (dtype={times.dtype})")
    lats, lons = _validate_coords(latitudes, longitudes, n_lat=sst.shape[1], n_lon=sst.shape[2])
    months = (times.astype("datetime64[M]").astype(np.int64) % 12 + 1).astype(np.int64)
    years = (times.astype("datetime64[Y]").astype(np.int64) + 1970).astype(np.int64)
    clean = np.where(np.isfinite(sst) & (sst >= -5.0) & (sst <= 50.0), sst, np.nan)
    return MonthlySST(sst=clean, latitudes=lats, longitudes=lons, months=months, years=years)


#: Modelos del walk-forward observado (predictores MJ → lluvia JJAS).
OBSERVED_MODEL_NAMES: tuple[str, ...] = ("atl3_nino34", "eani_nino34", "cani_nino34", "eani_cani_nino34")

#: Modelo de referencia de los Δ del walk-forward observado.
OBSERVED_REFERENCE_MODEL = "atl3_nino34"

_JJAS_MONTHS: tuple[int, ...] = (6, 7, 8, 9)
_MJ_MONTHS: tuple[int, ...] = (5, 6)


def _observed_covariates(eani: float, cani: float, atl3: float, oni: float, model: str) -> np.ndarray:
    if model == "atl3_nino34":
        return np.array([atl3, oni])
    if model == "eani_nino34":
        return np.array([eani, oni])
    if model == "cani_nino34":
        return np.array([cani, oni])
    if model == "eani_cani_nino34":
        return np.array([eani, cani, oni])
    raise ValueError(f"modelo observado desconocido: {model!r} (válidos: {list(OBSERVED_MODEL_NAMES)})")


def evaluate_observed_walk_forward(
    sst: np.ndarray,
    latitudes: Sequence[float] | np.ndarray,
    longitudes: Sequence[float] | np.ndarray,
    sst_months: Sequence[int] | np.ndarray,
    sst_years: Sequence[int] | np.ndarray,
    oni_monthly: np.ndarray,
    precip_by_band: Mapping[str, np.ndarray],
    precip_months: Sequence[int] | np.ndarray,
    precip_years: Sequence[int] | np.ndarray,
    precip_imputed_by_band: Mapping[str, np.ndarray] | None = None,
    *,
    min_train_years: int = 8,
) -> dict[str, MultiModelWalkForwardComparison]:
    """Walk-forward JJAS observado por banda, sin fuga de climatología.

    Para cada año de test Y y cada split, las anomalías SST (y por tanto
    los predictores MJ de EANI/CANI/ATL3) se calculan con climatología
    mensual estimada solo con años SST < Y (periodo expansivo desde el
    primer año SST); el ONI entra crudo (ya es una anomalía CPC; en
    ``--real`` se alinea con ``align_enso`` de VAL-003, mes central de
    cada triada). Objetivo: media JJAS de la precipitación mensual de
    la banda. Se excluyen del *score* los años cuyo JJAS tenga algún
    mes imputado (``precip_imputed_by_band``, p. ej. LOCF de la caché
    CHIRPS en VAL-003): ni su objetivo ni su entrenamiento se puntúan
    con datos inventados. Modelos: ATL3/EANI/CANI + ONI y EANI+CANI +
    ONI (CANI entra en dos), referencia Δ = ``atl3_nino34``.
    """
    arr = np.asarray(sst, dtype=float)
    if arr.ndim != 3:
        raise ValueError(f"sst debe ser 3D (tiempo, lat, lon), recibido shape {arr.shape}")
    if np.any(np.isinf(arr)):
        raise ValueError("el campo SST contiene infinitos")
    lats, lons = _validate_coords(latitudes, longitudes, n_lat=arr.shape[1], n_lon=arr.shape[2])
    sm, sy = _validate_months_years(sst_months, sst_years, arr.shape[0])
    oni = np.asarray(oni_monthly, dtype=float)
    if oni.ndim != 1 or oni.size != arr.shape[0] or not np.all(np.isfinite(oni)):
        raise ValueError(f"oni_monthly debe ser 1D finito alineado con la SST ({arr.shape[0]} meses), recibido shape {oni.shape}")
    if not precip_by_band:
        raise ValueError("precip_by_band no puede estar vacío")
    if min_train_years < 6:
        raise ValueError(f"min_train_years debe ser ≥ 6, recibido {min_train_years}")
    pm_raw = _as_int_array(precip_months, name="precip_months")
    py_raw = _as_int_array(precip_years, name="precip_years")
    if pm_raw.size != py_raw.size:
        raise ValueError(f"precip_months ({pm_raw.size}) y precip_years ({py_raw.size}) deben tener la misma longitud")
    if pm_raw.size and (pm_raw.min() < 1 or pm_raw.max() > 12):
        raise ValueError(f"precip_months deben estar en [1, 12], recibido rango [{pm_raw.min()}, {pm_raw.max()}]")
    oni_years, oni_mj = seasonal_mean(oni, sm, sy, _MJ_MONTHS)
    oni_by_year = {int(y): float(v) for y, v in zip(oni_years.tolist(), oni_mj.tolist(), strict=True)}
    sst_first_year = int(sy.min())
    split_cache: dict[int, dict[int, tuple[float, float, float]]] = {}

    def mj_predictors_for_split(test_year: int) -> dict[int, tuple[float, float, float]]:
        cached = split_cache.get(test_year)
        if cached is not None:
            return cached
        indices = compute_atlantic_nino_indices(arr, lats, lons, sm, sy, (sst_first_year, test_year - 1))
        ann_years, eani_mj = seasonal_mean(indices.eani, sm, sy, _MJ_MONTHS)
        _, cani_mj = seasonal_mean(indices.cani, sm, sy, _MJ_MONTHS)
        _, atl3_mj = seasonal_mean(indices.atl3, sm, sy, _MJ_MONTHS)
        by_year = {
            int(year): (float(e), float(c), float(a))
            for year, e, c, a in zip(ann_years.tolist(), eani_mj.tolist(), cani_mj.tolist(), atl3_mj.tolist(), strict=True)
        }
        split_cache[test_year] = by_year
        return by_year

    def design_for(model: str, year_list: np.ndarray, mj_by_year: Mapping[int, tuple[float, float, float]]) -> np.ndarray:
        rows = []
        for year in year_list.tolist():
            year_int = int(year)
            if year_int not in mj_by_year or year_int not in oni_by_year:
                raise ValueError(f"sin predictores MJ para el año {year_int} (SST u ONI incompletos)")
            eani_v, cani_v, atl3_v = mj_by_year[year_int]
            rows.append(_observed_covariates(eani_v, cani_v, atl3_v, oni_by_year[year_int], model))
        return np.array(rows, dtype=float)

    results: dict[str, MultiModelWalkForwardComparison] = {}
    for band, monthly in precip_by_band.items():
        series = np.asarray(monthly, dtype=float)
        if series.ndim != 1 or series.size != pm_raw.size or not np.all(np.isfinite(series)):
            raise ValueError(f"banda {band!r}: la precipitación debe ser 1D finita de longitud {pm_raw.size}, recibido shape {series.shape}")
        if precip_imputed_by_band is not None and band in precip_imputed_by_band:
            imputed = np.asarray(precip_imputed_by_band[band], dtype=bool)
            if imputed.size != pm_raw.size:
                raise ValueError(f"banda {band!r}: máscara de imputados de longitud {imputed.size} != {pm_raw.size}")
        else:
            imputed = np.zeros(pm_raw.size, dtype=bool)
        years_list: list[int] = []
        target_list: list[float] = []
        for year in sorted(set(py_raw.tolist())):
            sel = (py_raw == year) & np.isin(pm_raw, np.array(_JJAS_MONTHS))
            if int(sel.sum()) != len(_JJAS_MONTHS):
                continue  # año sin JJAS completo en la serie de precipitación
            if bool(np.any(imputed[sel])):
                continue  # JJAS con algún mes imputado: fuera del score
            if int(year) not in oni_by_year:
                continue
            years_list.append(int(year))
            target_list.append(float(np.mean(series[sel])))
        years_arr = np.asarray(years_list, dtype=np.int64)
        target_arr = np.asarray(target_list, dtype=float)
        if years_arr.size <= min_train_years:
            raise ValueError(f"banda {band!r}: solo {years_arr.size} años JJAS utilizables (≤ min_train_years={min_train_years})")
        n_test = years_arr.size - min_train_years
        obs = np.empty(n_test)
        mu_by: dict[str, np.ndarray] = {name: np.empty(n_test) for name in OBSERVED_MODEL_NAMES}
        crps_by: dict[str, np.ndarray] = {name: np.empty(n_test) for name in OBSERVED_MODEL_NAMES}
        crps_c = np.empty(n_test)
        for row, test_idx in enumerate(range(min_train_years, years_arr.size)):
            test_year = int(years_arr[test_idx])
            mj_by_year = mj_predictors_for_split(test_year)
            y_train = target_arr[:test_idx]
            obs[row] = target_arr[test_idx]
            for model in OBSERVED_MODEL_NAMES:
                x_train = design_for(model, years_arr[:test_idx], mj_by_year)
                x_test = design_for(model, years_arr[test_idx : test_idx + 1], mj_by_year)[0]
                mu, sigma = _fit_gaussian_ols(x_train, y_train, x_test)
                mu_by[model][row] = mu
                crps_by[model][row] = crps_gaussian(float(obs[row]), mu, sigma)
            clim_mu, clim_sigma = _climatology_gaussian(y_train)
            crps_c[row] = crps_gaussian(float(obs[row]), clim_mu, clim_sigma)
        results[str(band)] = _build_multi_comparison(
            years_arr[min_train_years:], obs, mu_by, crps_by, crps_c, OBSERVED_REFERENCE_MODEL
        )
    return results


# ---------------------------------------------------------------------------
# Demo sintética
# ---------------------------------------------------------------------------


def _corr(a: np.ndarray, b: np.ndarray) -> float:
    if a.size < 3 or float(np.std(a)) == 0.0 or float(np.std(b)) == 0.0:
        return float("nan")
    return float(np.corrcoef(a, b)[0, 1])


def _run_real(sst_path: Path | None, cache_dir: Path | None, oni_csv: Path | None) -> int:
    """Validación real (ronda 2): EOF vs proxy + walk-forward JJAS observado.

    Lee la SST OISST de ``data/raw/sst/``, la caché CHIRPS de VAL-003 y el
    ONI de ``data/raw/enso/oni.csv`` (``evaluation.real_data``), y imprime
    las correlaciones proxy-EOF (mensual y MJ, baseline 1991-2020, periodo
    1982-2018) y el ΔCRPSS por banda de latitud. Sin red: sin ficheros
    locales lanza FileNotFoundError con la ruta que falta.
    """
    import pandas as pd

    from mal_data_climate.evaluation.real_data import align_enso, default_cache_dir, load_real_precip

    root = Path(__file__).resolve().parents[2]
    sst_file = sst_path if sst_path is not None else default_oistt_path(root)
    oni_file = oni_csv if oni_csv is not None else root / "data" / "raw" / "enso" / "oni.csv"
    cache = cache_dir if cache_dir is not None else default_cache_dir()
    for required in (sst_file, oni_file):
        if not required.is_file():
            raise FileNotFoundError(f"--real: falta el fichero de datos: {required}")
    if not cache.is_dir():
        raise FileNotFoundError(f"--real: falta la caché CHIRPS de VAL-003: {cache}")

    data = load_oistt_monthly(sst_file)
    sel = (data.years >= 1982) & (data.years <= 2018)
    if int(sel.sum()) < 24:
        raise ValueError(f"--real: la SST no cubre 1982-2018 ({int(data.years.min())}-{int(data.years.max())})")
    anomalies = sst_anomalies(data.sst, data.months, data.years, (1991, 2020))
    eofs = estimate_atlantic_nino_eofs(anomalies[sel], data.latitudes, data.longitudes)
    proxy = compute_atlantic_nino_indices(data.sst, data.latitudes, data.longitudes, data.months, data.years, (1991, 2020))
    months_sel = data.months[sel]
    years_sel = data.years[sel]
    print("VALIDACION REAL — SST OISST + lluvia CHIRPS + ONI observados (sin datos sinteticos)")
    print(f"SST: {sst_file.name} meses={data.sst.shape[0]} anios={int(data.years.min())}-{int(data.years.max())} grid={data.sst.shape[1]}x{data.sst.shape[2]}")
    print(
        f"EOF Atlantico Nino: celdas oceano usadas={eofs.n_cells_used} "
        f"varianza PC1={eofs.variance_fraction_pc1:.4f} PC3={eofs.variance_fraction_pc3:.4f} "
        f"(baseline 1991-2020, periodo 1982-2018, n={int(sel.sum())} meses)"
    )
    for label, proxy_series, eof_series in (
        ("EANI", proxy.eani[sel], eofs.eani_eof),
        ("CANI", proxy.cani[sel], eofs.cani_eof),
    ):
        print(f"  {label} proxy-vs-EOF mensual: r={_corr(proxy_series, eof_series):+.4f}")
        _, proxy_mj = seasonal_mean(proxy_series, months_sel, years_sel, _MJ_MONTHS)
        _, eof_mj = seasonal_mean(eof_series, months_sel, years_sel, _MJ_MONTHS)
        print(f"  {label} proxy-vs-EOF MJ:     r={_corr(proxy_mj, eof_mj):+.4f} (n={years_sel.max() - years_sel.min() + 1} anios)")

    precip = load_real_precip(cache, start="2000-01-01", end=f"{int(data.years.max())}-12-01")
    frame = pd.read_csv(oni_file)
    sst_dates = pd.to_datetime({"year": data.years, "month": data.months, "day": np.ones(data.years.size, dtype=int)})
    oni_monthly = align_enso(frame, sst_dates)
    precip_months = np.asarray([int(d.month) for d in precip.dates], dtype=np.int64)
    precip_years = np.asarray([int(d.year) for d in precip.dates], dtype=np.int64)
    results = evaluate_observed_walk_forward(
        data.sst,
        data.latitudes,
        data.longitudes,
        data.months,
        data.years,
        oni_monthly,
        precip.precip_by_biome,
        precip_months,
        precip_years,
        precip.imputed_by_biome,
    )
    print(f"\nWalk-forward JJAS observado (MJ -> JJAS, min_train=8; meses CHIRPS ausentes: {list(precip.missing_months)})")
    for band, result in results.items():
        print(f"\n[{band}] test={result.test_years.tolist()} (n_test={result.test_years.size})")
        print(f"  CRPS climatologia={result.crps_climatology:.3f}")
        for model in result.model_names:
            print(
                f"  {model:18s} CRPS={result.crps_by_model_mean[model]:8.3f} "
                f"CRPSS={result.crpss_by_model[model]:+.4f} delta_vs_ATL3={result.delta_crpps_vs_reference[model]:+.4f}"
            )
        print(f"  delta (EANI+CANI) vs EANI = {result.crpss_by_model['eani_cani_nino34'] - result.crpss_by_model['eani_nino34']:+.4f}")
    print("\nOJO: n_test pequeno y predictores MJ correlacionados; el signo observado es el que hay, sin barrido de configuraciones.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m mal_data_climate.ml.eani_cani",
        description="Atlantic Niño CAN/EAN + barrera primaveral ENSO (demo sintética / validación real).",
    )
    parser.add_argument("--demo", action="store_true", help="ejecuta con datos sintéticos etiquetados")
    parser.add_argument("--real", action="store_true", help="validación con SST OISST + CHIRPS + ONI reales locales (sin red)")
    parser.add_argument("--sst-path", type=Path, default=None, help="NetCDF OISST mensual (defecto: data/raw/sst/oisst_v21_*.nc del repo)")
    parser.add_argument("--cache-dir", type=Path, default=None, help="caché CHIRPS de VAL-003 (defecto: evaluation.real_data.default_cache_dir)")
    parser.add_argument("--oni-csv", type=Path, default=None, help="CSV ONI year,month,oni (defecto: data/raw/enso/oni.csv del repo)")
    args = parser.parse_args(argv)
    if args.demo and args.real:
        print("uso: --demo (sintética) o --real (observada), no ambos")
        return 2
    if args.real:
        try:
            return _run_real(args.sst_path, args.cache_dir, args.oni_csv)
        except (FileNotFoundError, ValueError) as exc:
            print(f"error --real: {exc}")
            return 2
    if not args.demo:
        print("uso: --demo para la demo sintética; --real para la validación observada")
        return 0

    print("DEMO SINTETICA — datos inventados y etiquetados, NO una prediccion real")
    print("Cajas (proxy de caja; el paper define CANI/EANI por EOF, ver docstring del modulo):")
    for box in ALL_BOXES:
        print(f"  {box.name:5s} lon [{box.lon_min:+.0f}, {box.lon_max:+.0f}]  lat [{box.lat_min:+.0f}, {box.lat_max:+.0f}]")

    fixture = make_synthetic_atlantic_fixture()
    indices = compute_atlantic_nino_indices(
        fixture.sst,
        fixture.latitudes,
        fixture.longitudes,
        fixture.months,
        fixture.years,
        baseline_years=(int(fixture.annual_years[0]), int(fixture.annual_years[-1])),
    )
    _, eani_mj = seasonal_mean(indices.eani, fixture.months, fixture.years, (5, 6))
    _, cani_mj = seasonal_mean(indices.cani, fixture.months, fixture.years, (5, 6))
    _, atl3_mj = seasonal_mean(indices.atl3, fixture.months, fixture.years, (5, 6))
    corr_eani = _corr(eani_mj, fixture.rainfall_jjas)
    corr_atl3 = _corr(atl3_mj, fixture.rainfall_jjas)
    corr_cani = _corr(cani_mj, fixture.rainfall_jjas)
    print(f"\nCorrelacion MJ vs lluvia JJAS sintetica: EANI {corr_eani:+.3f}  ATL3 {corr_atl3:+.3f}  CANI {corr_cani:+.3f}")
    print("(esperado por construccion: EANI > ATL3 >> CANI, como en Xing et al. 2024)")

    phases = classify_enso_phases(fixture.nino34)
    barrier = estimate_barrier_transition_matrices(phases, fixture.months)
    print("\nMatriz de transicion ENSO — regimen de barrera primaveral (origen MAM):")
    print(np.round(barrier[BARRIER_LABEL], 3))
    print("Matriz de transicion ENSO — resto del anio:")
    print(np.round(barrier[NON_BARRIER_LABEL], 3))
    persist_barrier = float(np.mean(np.diag(barrier[BARRIER_LABEL])))
    persist_rest = float(np.mean(np.diag(barrier[NON_BARRIER_LABEL])))
    print(f"persistencia (diagonal media): barrera {persist_barrier:.3f}  resto {persist_rest:.3f}")
    print("(la serie ENSO sintetica no lleva plantada fisica de barrera: esa diferencia es ruido muestral)")

    result = evaluate_synthetic_walk_forward(fixture)
    print(f"\nWalk-forward JJAS sur/costa sintetica ({result.test_years.size} anios de test, MJ -> JJAS):")
    print(f"  CRPS medio  [EANI+Nino3.4] {result.crps_eani_nino34:.3f}   [ATL3+Nino3.4] {result.crps_atl3_nino34:.3f}   climatologia {result.crps_climatology:.3f}")
    print(f"  CRPSS vs climatologia: EANI+Nino3.4 {result.crpss_eani_nino34:+.4f}   ATL3+Nino3.4 {result.crpss_atl3_nino34:+.4f}")
    print(f"  DeltaCRPSS literal: {result.delta_crpps:+.4f}")
    if result.delta_crpps >= 0.02:
        print("  -> la fixture construida SI alcanza el umbral +0.02 del backlog (senal EAN plantada a proposito).")
    else:
        print("  -> la fixture NO alcanza el umbral +0.02 del backlog; se reporta tal cual, sin maquillar.")
    print("  OJO: es una fixture con la senal EAN construida; no demuestra skill en datos reales.")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
