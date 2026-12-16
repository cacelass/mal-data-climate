"""Gradiente SST interhemisférico invernal y lluvia JJAS (CLIMATE-019).

Base científica: Bello & Li (2025), *Environmental Research Letters*
(beat DOI 10.1088/1748-9326/ae01c0): el gradiente SST interhemisférico
invernal (DJF) persiste hasta JAS, intensifica la excursión del monzón
de África occidental (SHL) y se correlaciona con la lluvia del Sahel en
JAS (r = 0.65). Este módulo pone a prueba ese mecanismo como predictor
estacional de la lluvia JJAS de Ghana (bandas de latitud coastal/forest/
savanna de ``evaluation.real_data``, VAL-003/DATA-011), sin barrer
configuraciones: las cinco de :data:`MODEL_NAMES` son las pre-registradas.

**Etiqueta obligatoria del índice de gradiente.** La SST local disponible
es el subset OISST ``40W-20E/10S-10N`` (``data/raw/sst/``, procedencia en
el sidecar ``oisst_provenance.json``), así que el gradiente es un

    proxy truncado (no AMM/SSTID canónico; la caja corta la TNA a 5-10N)

definido como ``G = z(SST 5-10N, 40-15W) − z(SST 10S-5S, 40-15W)`` en la
estación (DJF o MAM) del año objetivo. No debe citarse como el índice
AMM/SSTID de la literatura: la caja truncada no contiene la TNA canónica
completa (solo su franja 5-10N) ni la TSA completa al sur.

Sin fuga (la regla central del experimento):

- Para cada año de test ``Y`` (walk-forward expansivo ``train < Y``), las
  anomalías de caja se calculan contra la climatología mensual de la
  serie de caja estimada **solo con años < Y** (:func:`expanding_anomalies`).
  La climatología del predictor nunca usa datos ``>= Y``.
- Las ``z`` del gradiente usan media/desviación de los años de la estación
  con año ``< Y`` (:func:`gradient_series`); el año ``Y`` se estandariza
  con estadísticas ajenas a él (sus meses DJF/MAM/MJ sí son el predictor,
  legítimamente anteriores a JJAS).
- La regresión gaussiana (OLS con intercepto, sigma de residuos) se ajusta
  solo con años objetivo ``< Y``; el CRPS gaussiano y el skill contra
  climatología reutilizan ``evaluation.hindcast``. La climatología de
  referencia del objetivo JJAS es la gaussiana (media, desv.) de los años
  de entrenamiento (equivalente local documentado en ``_climatology_gaussian``).

Modelos (predictores MJ → objetivo JJAS anual por banda; ver
:func:`design_row` para las covariables exactas de cada uno):

1. ``atl3_oni`` — incumbente: ATL3(MJ) + ONI(MJ).
2. ``atl3_oni_g_djf`` — incumbente + G_DJF (invernal).
3. ``atl3_oni_g_mam`` — incumbente + G_MAM (primaveral).
4. ``atl3_oni_posneg`` — ATL3(MJ) + ONI+(MJ) + ONI−(MJ), con
   ONI+ = max(ONI,0) y ONI− = min(ONI,0) (asimetría El Niño/La Niña).
5. ``atl3_oni_interaction`` — incumbente + interacción ONI×ATL3.

Gate pre-registrado **en código** (:func:`gate_verdict_for_model`): un
predictor nuevo solo se adopta si ΔCRPSS vs el incumbente ≥ +0.02 en
coastal Y en forest sin degradar savanna (Δ_savanna < −0.02 veta). La
tabla se reporta tal cual, con negativos incluidos.

    python -m mal_data_climate.ml.atlantic_gradient --real   # datos locales
    python -m mal_data_climate.ml.atlantic_gradient --demo   # sintético etiquetado (respaldo)
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from mal_data_climate.evaluation.hindcast import crps_gaussian, crps_skill
from mal_data_climate.evaluation.real_data import align_enso, default_cache_dir, load_real_precip
from mal_data_climate.ml.eani_cani import ATL3_BOX, SSTBox, box_mean_anomaly, latest_oistt_file, load_oistt_monthly

__all__ = [
    "ATL3_BOX",
    "BAND_ORDER",
    "CANDIDATE_MODELS",
    "GATE_MIN_DELTA_CRPSS",
    "GATE_SAVANNA_MIN_DELTA",
    "MODEL_NAMES",
    "NORTH_BOX",
    "PROXY_LABEL",
    "REFERENCE_MODEL",
    "SOUTH_BOX",
    "BandGradientResult",
    "BoxMonthlySeries",
    "GateVerdict",
    "PredictorRow",
    "SyntheticGradientFixture",
    "default_sst_path",
    "design_row",
    "evaluate_observed_walk_forward",
    "expanding_anomalies",
    "gate_verdict_for_model",
    "gate_verdicts",
    "gradient_series",
    "load_sst_provenance",
    "main",
    "make_box_monthly_series",
    "make_synthetic_gradient_fixture",
    "oni_decomposition",
    "predictors_for_split",
    "seasonal_mean_by_year",
]

Float1D = np.ndarray[tuple[int], np.dtype[np.float64]]
Float2D = np.ndarray[tuple[int, int], np.dtype[np.float64]]
Int1D = np.ndarray[tuple[int], np.dtype[np.int64]]

#: Etiqueta del gradiente con la caja local truncada. Ver docstring del módulo.
PROXY_LABEL = "proxy truncado 40W-20E/10S-10N (no AMM/SSTID canónico; la caja corta la TNA a 5-10N)"

#: Caja norte del gradiente: TNA truncada a 5-10N (dentro del subset local),
#: 40-15W. NO es la caja TNA canónica.
NORTH_BOX = SSTBox(name="TNA_trunc_5_10N_40_15W", lon_min=-40.0, lon_max=-15.0, lat_min=5.0, lat_max=10.0)

#: Caja sur del gradiente: 10S-5S, 40-15W (TSA truncada al subset local).
SOUTH_BOX = SSTBox(name="TSA_10S_5S_40_15W", lon_min=-40.0, lon_max=-15.0, lat_min=-10.0, lat_max=-5.0)

#: Modelos pre-registrados del experimento. Ni uno más.
MODEL_NAMES: tuple[str, ...] = (
    "atl3_oni",
    "atl3_oni_g_djf",
    "atl3_oni_g_mam",
    "atl3_oni_posneg",
    "atl3_oni_interaction",
)

#: Modelo incumbente de referencia para los ΔCRPSS y el gate.
REFERENCE_MODEL = "atl3_oni"

#: Predictores «nuevos» evaluados por el gate (todos salvo el incumbente).
CANDIDATE_MODELS: tuple[str, ...] = tuple(m for m in MODEL_NAMES if m != REFERENCE_MODEL)

#: Bandas del experimento (estratos de latitud de real_data, VAL-003).
BAND_ORDER: tuple[str, ...] = ("coastal", "forest", "savanna")

#: Gate pre-registrado: Δ mínimo en coastal Y forest.
GATE_MIN_DELTA_CRPSS = 0.02

#: Gate pre-registrado: savanna no debe degradar por debajo de este Δ.
GATE_SAVANNA_MIN_DELTA = -0.02

_JJAS_MONTHS: tuple[int, ...] = (6, 7, 8, 9)

#: Estación -> tuplas (mes, desplazamiento de año respecto al año objetivo).
#: DJF del año Y = dic(Y-1), ene(Y), feb(Y): el invierno que precede a JJAS(Y).
_SEASON_OFFSETS: dict[str, tuple[tuple[int, int], ...]] = {
    "DJF": ((12, -1), (1, 0), (2, 0)),
    "MAM": ((3, 0), (4, 0), (5, 0)),
    "MJ": ((5, 0), (6, 0)),
    "JJAS": ((6, 0), (7, 0), (8, 0), (9, 0)),
}

_DEFAULT_SST_NAME = "oisst_v21_monthly_atlantic_40W20E_10S10N_1982-2020.nc"
_PROVENANCE_NAME = "oisst_provenance.json"


# ---------------------------------------------------------------------------
# Validación y utilidades temporales
# ---------------------------------------------------------------------------


def _float_1d(values: Sequence[float] | np.ndarray, *, name: str) -> Float1D:
    arr = np.asarray(values, dtype=np.float64)
    if arr.ndim != 1:
        raise ValueError(f"{name} debe ser 1D, recibido shape {arr.shape}")
    out: Float1D = arr
    return out


def _int_1d(values: Sequence[int] | np.ndarray, *, name: str) -> Int1D:
    raw = np.asarray(values)
    if raw.ndim != 1:
        raise ValueError(f"{name} debe ser 1D, recibido shape {raw.shape}")
    as_float = raw.astype(float)
    if raw.size and (not np.all(np.isfinite(as_float)) or not np.all(as_float == np.round(as_float))):
        raise ValueError(f"{name} deben ser enteros finitos")
    out: Int1D = as_float.astype(np.int64)
    return out


def _validate_months_years(
    months: Sequence[int] | np.ndarray,
    years: Sequence[int] | np.ndarray,
    n_time: int,
) -> tuple[Int1D, Int1D]:
    m = _int_1d(months, name="months")
    y = _int_1d(years, name="years")
    if m.size != n_time or y.size != n_time:
        raise ValueError(f"months/years deben tener longitud {n_time}, recibido {m.size} y {y.size}")
    if m.size and (m.min() < 1 or m.max() > 12):
        raise ValueError(f"months deben estar en [1, 12], recibido rango [{m.min()}, {m.max()}]")
    return m, y


def _dates_from_months_years(months: Int1D, years: Int1D) -> pd.DatetimeIndex:
    parsed = pd.to_datetime({"year": years, "month": months, "day": np.ones(years.size, dtype=int)})
    return pd.DatetimeIndex(parsed)


def seasonal_mean_by_year(
    dates: pd.DatetimeIndex,
    series: Sequence[float] | np.ndarray,
    *,
    season: str,
) -> dict[int, float]:
    """Media estacional por año objetivo; años incompletos se omiten.

    ``season`` ∈ {DJF, MAM, MJ, JJAS} con el desplazamiento de año de
    :data:`_SEASON_OFFSETS` (DJF de Y usa dic(Y−1)+ene(Y)+feb(Y)). Un año
    objetivo solo entra si están todos los meses de la estación y finitos:
    p. ej. DJF(1982) con la SST desde 1982-01 carece de dic-1981 y se omite,
    en vez de promediar una estación a medias.
    """
    if season not in _SEASON_OFFSETS:
        raise ValueError(f"season debe ser una de {sorted(_SEASON_OFFSETS)}, recibido {season!r}")
    values = _float_1d(series, name="series")
    if values.size != len(dates):
        raise ValueError(f"series ({values.size}) y dates ({len(dates)}) deben tener la misma longitud")
    lookup: dict[tuple[int, int], float] = {}
    for stamp, value in zip(dates, values, strict=True):
        key = (int(stamp.year), int(stamp.month))
        if key in lookup:
            raise ValueError(f"fecha duplicada en la serie mensual: {key}")
        lookup[key] = float(value)
    result: dict[int, float] = {}
    if not lookup:
        return result
    offsets = _SEASON_OFFSETS[season]
    for year in range(min(y for y, _m in lookup), max(y for y, _m in lookup) + 1):
        picked: list[float] = []
        complete = True
        for month, offset in offsets:
            picked_value = lookup.get((year + offset, month))
            if picked_value is None or not np.isfinite(picked_value):
                complete = False
                break
            picked.append(picked_value)
        if complete:
            result[year] = float(np.mean(picked))
    return result


def expanding_anomalies(
    series: Sequence[float] | np.ndarray,
    months: Sequence[int] | np.ndarray,
    years: Sequence[int] | np.ndarray,
    *,
    test_year: int,
) -> Float1D:
    """Anomalías contra la climatología mensual estimada solo con años < ``test_year``.

    Para cada mes calendario, la climatología es la media de ``series`` en
    ese mes sobre los años estrictamente anteriores a ``test_year`` (periodo
    expansivo por split). Perturbar valores de años ``>= test_year`` no
    cambia ninguna anomalía de años ``< test_year`` ni la climatología; la
    anomalía del propio ``test_year`` usa esa climatología ajena a él.
    Meses sin historia de entrenamiento quedan NaN (los omite la agregación
    estacional, nunca se rellenan con futuro).
    """
    values = _float_1d(series, name="series")
    m, y = _validate_months_years(months, years, values.size)
    out = np.full(values.shape, np.nan, dtype=np.float64)
    for month in range(1, 13):
        in_month = m == month
        if not np.any(in_month):
            continue
        train = in_month & (y < test_year) & np.isfinite(values)
        if not np.any(train):
            continue
        clim = float(np.mean(values[train]))
        out[in_month] = values[in_month] - clim
    result: Float1D = out
    return result


def gradient_series(
    north_seasonal: Mapping[int, float],
    south_seasonal: Mapping[int, float],
    *,
    test_year: int,
) -> dict[int, float]:
    """``G = z(norte) − z(sur)`` por año, con z de estadísticas solo ``< test_year``.

    Media y desviación (poblacional) de cada caja se estiman con los años
    de la estación presentes en ambas cajas y con año ``< test_year``; el
    resto de años (incluido ``test_year``, el predictor legítimo) se
    estandariza con esas estadísticas. Desviación cero en entrenamiento →
    ``ValueError`` (gradiente indefinido, no rellenado en silencio).
    """
    common = sorted(set(north_seasonal) & set(south_seasonal))
    for year in common:
        if not (np.isfinite(north_seasonal[year]) and np.isfinite(south_seasonal[year])):
            raise ValueError(f"valor estacional no finito en {year}: norte={north_seasonal[year]}, sur={south_seasonal[year]}")
    train_years = [y for y in common if y < test_year]
    if len(train_years) < 2:
        raise ValueError(f"se necesitan ≥2 años < {test_year} para estandarizar el gradiente, hay {len(train_years)}")
    stats: dict[str, tuple[float, float]] = {}
    for label, seasonal in (("norte", north_seasonal), ("sur", south_seasonal)):
        train_values = np.array([seasonal[y] for y in train_years], dtype=np.float64)
        mean = float(np.mean(train_values))
        std = float(np.std(train_values))
        if not np.isfinite(std) or std <= 0.0:
            raise ValueError(f"desviación cero en entrenamiento (<{test_year}) para la caja {label}: z indefinida")
        stats[label] = (mean, std)
    mean_n, std_n = stats["norte"]
    mean_s, std_s = stats["sur"]
    return {y: (north_seasonal[y] - mean_n) / std_n - (south_seasonal[y] - mean_s) / std_s for y in common}


def oni_decomposition(oni_mj: float) -> tuple[float, float]:
    """Descompone ONI(MJ) en ONI+ = max(ONI,0) y ONI− = min(ONI,0)."""
    value = float(oni_mj)
    if not np.isfinite(value):
        raise ValueError(f"oni_mj no finito: {value}")
    return max(value, 0.0), min(value, 0.0)


# ---------------------------------------------------------------------------
# Series de caja mensuales y predictores por split
# ---------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class BoxMonthlySeries:
    """Medias mensuales SST (°C) de las cajas ATL3/norte/sur, ya alineadas."""

    atl3: Float1D
    north: Float1D
    south: Float1D
    months: Int1D
    years: Int1D
    dates: pd.DatetimeIndex


def make_box_monthly_series(
    sst: np.ndarray,
    latitudes: Sequence[float] | np.ndarray,
    longitudes: Sequence[float] | np.ndarray,
    months: Sequence[int] | np.ndarray,
    years: Sequence[int] | np.ndarray,
) -> BoxMonthlySeries:
    """Extrae las tres series de caja desde un campo SST (tiempo, lat, lon).

    Media ponderada por cos(lat) que ignora NaN (tierra) vía
    ``eani_cani.box_mean_anomaly`` —la misma media de caja de CLIMATE-014,
    aplicada aquí sobre SST bruta; las anomalías se calculan después por
    split con :func:`expanding_anomalies`. Con máscara de tierra estática
    (caso OISST) esto es equivalente a promediar la anomalía por celda.
    """
    arr = np.asarray(sst, dtype=float)
    if arr.ndim != 3:
        raise ValueError(f"sst debe ser 3D (tiempo, lat, lon), recibido shape {arr.shape}")
    if np.any(np.isinf(arr)):
        raise ValueError("el campo SST contiene infinitos")
    m, y = _validate_months_years(months, years, arr.shape[0])
    dates = _dates_from_months_years(m, y)
    if not dates.is_monotonic_increasing or not dates.is_unique:
        raise ValueError("las fechas mensuales SST deben ser crecientes y únicas")

    def _box(box: SSTBox) -> Float1D:
        series: Float1D = np.asarray(box_mean_anomaly(arr, latitudes, longitudes, box), dtype=np.float64)
        return series

    return BoxMonthlySeries(atl3=_box(ATL3_BOX), north=_box(NORTH_BOX), south=_box(SOUTH_BOX), months=m, years=y, dates=dates)


@dataclass(frozen=True)
class PredictorRow:
    """Predictores de un año objetivo (ATL3/ONI en MJ; gradientes DJF/MAM)."""

    atl3_mj: float
    oni_mj: float
    g_djf: float
    g_mam: float

    @property
    def oni_pos(self) -> float:
        return oni_decomposition(self.oni_mj)[0]

    @property
    def oni_neg(self) -> float:
        return oni_decomposition(self.oni_mj)[1]

    @property
    def oni_x_atl3(self) -> float:
        return float(self.oni_mj * self.atl3_mj)


def predictors_for_split(
    box_series: BoxMonthlySeries,
    oni_monthly: Sequence[float] | np.ndarray,
    *,
    test_year: int,
) -> dict[int, PredictorRow]:
    """Fila de predictores por año para el split de test ``test_year``, sin fuga.

    Anomalías de las tres cajas vs climatología mensual expansiva (< test_year),
    ATL3 en MJ, gradientes DJF/MAM con z de años < test_year, ONI crudo en MJ
    (ya es anomalía CPC). Solo se devuelven años con los cuatro predictores
    disponibles (muestra común a los cinco modelos: comparaciones justas).
    """
    oni = _float_1d(oni_monthly, name="oni_monthly")
    if oni.size != box_series.months.size:
        raise ValueError(f"oni_monthly ({oni.size}) debe alinearse con la SST ({box_series.months.size} meses)")
    if not np.all(np.isfinite(oni)):
        raise ValueError("oni_monthly contiene valores no finitos")
    atl_anom = expanding_anomalies(box_series.atl3, box_series.months, box_series.years, test_year=test_year)
    north_anom = expanding_anomalies(box_series.north, box_series.months, box_series.years, test_year=test_year)
    south_anom = expanding_anomalies(box_series.south, box_series.months, box_series.years, test_year=test_year)
    atl3_mj = seasonal_mean_by_year(box_series.dates, atl_anom, season="MJ")
    g_djf = gradient_series(
        seasonal_mean_by_year(box_series.dates, north_anom, season="DJF"),
        seasonal_mean_by_year(box_series.dates, south_anom, season="DJF"),
        test_year=test_year,
    )
    g_mam = gradient_series(
        seasonal_mean_by_year(box_series.dates, north_anom, season="MAM"),
        seasonal_mean_by_year(box_series.dates, south_anom, season="MAM"),
        test_year=test_year,
    )
    oni_mj = seasonal_mean_by_year(box_series.dates, oni, season="MJ")
    common = sorted(set(atl3_mj) & set(g_djf) & set(g_mam) & set(oni_mj))
    if not common:
        raise ValueError(f"sin años con los cuatro predictores para el split {test_year}")
    return {
        year: PredictorRow(atl3_mj=float(atl3_mj[year]), oni_mj=float(oni_mj[year]), g_djf=float(g_djf[year]), g_mam=float(g_mam[year]))
        for year in common
    }


def design_row(row: PredictorRow, model: str) -> Float1D:
    """Covariables (sin intercepto) del modelo ``model`` para una fila anual."""
    if model == "atl3_oni":
        values = [row.atl3_mj, row.oni_mj]
    elif model == "atl3_oni_g_djf":
        values = [row.atl3_mj, row.oni_mj, row.g_djf]
    elif model == "atl3_oni_g_mam":
        values = [row.atl3_mj, row.oni_mj, row.g_mam]
    elif model == "atl3_oni_posneg":
        values = [row.atl3_mj, row.oni_pos, row.oni_neg]
    elif model == "atl3_oni_interaction":
        values = [row.atl3_mj, row.oni_mj, row.oni_x_atl3]
    else:
        raise ValueError(f"modelo desconocido: {model!r} (válidos: {list(MODEL_NAMES)})")
    out: Float1D = np.asarray(values, dtype=np.float64)
    return out


# ---------------------------------------------------------------------------
# Walk-forward gaussiano MJ -> JJAS por banda
# ---------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class BandGradientResult:
    """CRPS/CRPSS walk-forward de una banda para los cinco modelos."""

    band: str
    test_years: Int1D
    observations: Float1D
    model_names: tuple[str, ...]
    reference_model: str
    crps_by_model: dict[str, Float1D]
    crps_climatology_by_year: Float1D
    crps_climatology: float
    crps_by_model_mean: dict[str, float]
    crpss_by_model: dict[str, float]
    delta_crpps_vs_incumbent: dict[str, float]


def _fit_gaussian_ols(x_train: Float2D, y_train: Float1D, x_test: Float1D) -> tuple[float, float]:
    """OLS con intercepto → (mu_test, sigma de residuos en train). Maquinaria de hindcast."""
    n, k = x_train.shape
    design = np.column_stack([np.ones(n), x_train])
    coef, *_rest = np.linalg.lstsq(design, y_train, rcond=None)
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
    mu = float(np.concatenate([[1.0], np.asarray(x_test, dtype=np.float64)]) @ coef)
    return mu, sigma


def _climatology_gaussian(y_train: Float1D) -> tuple[float, float]:
    """Climatología del objetivo anual: N(media, desv.) de train. Equivalente a hindcast."""
    mu = float(np.mean(y_train))
    sigma = float(np.std(y_train, ddof=1)) if y_train.size > 1 else 0.0
    return mu, sigma


def _build_band_result(
    band: str,
    test_years: Int1D,
    observations: Float1D,
    crps_by_model: dict[str, Float1D],
    crps_clim: Float1D,
) -> BandGradientResult:
    if test_years.size == 0 or crps_clim.size == 0:
        raise ValueError(f"banda {band!r}: sin años de test")
    mean_clim = float(np.mean(crps_clim))
    means = {name: float(np.mean(values)) for name, values in crps_by_model.items()}
    crpss = {name: float(crps_skill(means[name], mean_clim)) for name in crps_by_model}
    delta = {name: float(crpss[name] - crpss[REFERENCE_MODEL]) for name in crps_by_model}
    return BandGradientResult(
        band=band,
        test_years=test_years,
        observations=observations,
        model_names=MODEL_NAMES,
        reference_model=REFERENCE_MODEL,
        crps_by_model=crps_by_model,
        crps_climatology_by_year=crps_clim,
        crps_climatology=mean_clim,
        crps_by_model_mean=means,
        crpss_by_model=crpss,
        delta_crpps_vs_incumbent=delta,
    )


def evaluate_observed_walk_forward(
    sst: np.ndarray,
    latitudes: Sequence[float] | np.ndarray,
    longitudes: Sequence[float] | np.ndarray,
    sst_months: Sequence[int] | np.ndarray,
    sst_years: Sequence[int] | np.ndarray,
    oni_monthly: Sequence[float] | np.ndarray,
    precip_by_band: Mapping[str, Sequence[float] | np.ndarray],
    precip_months: Sequence[int] | np.ndarray,
    precip_years: Sequence[int] | np.ndarray,
    precip_imputed_by_band: Mapping[str, Sequence[bool] | np.ndarray] | None = None,
    *,
    min_train_years: int = 12,
    test_start_year: int = 2001,
    test_end_year: int = 2020,
) -> dict[str, BandGradientResult]:
    """Walk-forward expansivo MJ→JJAS por banda, con el gate sin configuraciones extra.

    Para cada año de test ``Y`` en ``[test_start_year, test_end_year]`` los
    predictores se recalculan con climatología/z solo de años ``< Y``
    (:func:`predictors_for_split`) y cada modelo se ajusta solo con años
    ``< Y``. Objetivo: media JJAS de la precipitación mensual de la banda.
    Se excluyen del *score* (train y test) los años sin JJAS completo o con
    algún mes imputado (p. ej. LOCF de la caché CHIRPS), y los años sin los
    cuatro predictores —la misma muestra para los cinco modelos—.

    ``min_train_years >= 12`` es requisito del experimento pre-registrado:
    valores menores se rechazan en vez de aceptarse en silencio.
    """
    if min_train_years < 12:
        raise ValueError(f"min_train_years debe ser ≥ 12 (requisito CLIMATE-019), recibido {min_train_years}")
    if test_start_year > test_end_year:
        raise ValueError(f"test_start_year ({test_start_year}) > test_end_year ({test_end_year})")
    box_series = make_box_monthly_series(sst, latitudes, longitudes, sst_months, sst_years)
    oni = _float_1d(oni_monthly, name="oni_monthly")
    if oni.size != box_series.months.size or not np.all(np.isfinite(oni)):
        raise ValueError("oni_monthly debe ser 1D finito alineado con la SST")
    pm = _int_1d(precip_months, name="precip_months")
    py = _int_1d(precip_years, name="precip_years")
    if pm.size != py.size:
        raise ValueError(f"precip_months ({pm.size}) y precip_years ({py.size}) deben tener la misma longitud")
    if pm.size and (pm.min() < 1 or pm.max() > 12):
        raise ValueError("precip_months deben estar en [1, 12]")

    # Años con predictor nominal completo (presencia, independiente del split).
    nominal = (
        set(seasonal_mean_by_year(box_series.dates, box_series.atl3, season="MJ"))
        & set(seasonal_mean_by_year(box_series.dates, box_series.north, season="DJF"))
        & set(seasonal_mean_by_year(box_series.dates, box_series.south, season="DJF"))
        & set(seasonal_mean_by_year(box_series.dates, box_series.north, season="MAM"))
        & set(seasonal_mean_by_year(box_series.dates, box_series.south, season="MAM"))
        & set(seasonal_mean_by_year(box_series.dates, oni, season="MJ"))
    )
    split_cache: dict[int, dict[int, PredictorRow]] = {}

    def rows_for_split(test_year: int) -> dict[int, PredictorRow]:
        cached = split_cache.get(test_year)
        if cached is None:
            cached = predictors_for_split(box_series, oni, test_year=test_year)
            split_cache[test_year] = cached
        return cached

    def design_for(model: str, year_list: Sequence[int], rows_by_year: Mapping[int, PredictorRow]) -> Float2D:
        rows: list[Float1D] = []
        for year in year_list:
            row = rows_by_year.get(int(year))
            if row is None:
                raise ValueError(f"sin predictores completos para el año {int(year)} en el modelo {model}")
            rows.append(design_row(row, model))
        out: Float2D = np.asarray(rows, dtype=np.float64)
        return out

    if not precip_by_band:
        raise ValueError("precip_by_band no puede estar vacío")
    results: dict[str, BandGradientResult] = {}
    for band, monthly in precip_by_band.items():
        series = _float_1d(monthly, name=f"precip[{band}]")
        if series.size != pm.size or not np.all(np.isfinite(series)):
            raise ValueError(f"banda {band!r}: la precipitación debe ser 1D finita de longitud {pm.size}")
        if precip_imputed_by_band is not None and band in precip_imputed_by_band:
            imputed = np.asarray(precip_imputed_by_band[band], dtype=bool).ravel()
            if imputed.size != pm.size:
                raise ValueError(f"banda {band!r}: máscara de imputados de longitud {imputed.size} != {pm.size}")
        else:
            imputed = np.zeros(pm.size, dtype=bool)
        years_list: list[int] = []
        target_list: list[float] = []
        for year in sorted(set(int(y) for y in py.tolist())):
            if year > test_end_year or year not in nominal:
                continue
            sel = (py == year) & np.isin(pm, np.array(_JJAS_MONTHS))
            if int(sel.sum()) != len(_JJAS_MONTHS):
                continue
            if bool(np.any(imputed[sel])):
                continue
            years_list.append(year)
            target_list.append(float(np.mean(series[sel])))
        years_arr: Int1D = np.asarray(years_list, dtype=np.int64)
        target_arr: Float1D = np.asarray(target_list, dtype=np.float64)
        test_indices = [
            idx for idx in range(years_arr.size) if test_start_year <= int(years_arr[idx]) <= test_end_year and idx >= min_train_years
        ]
        if not test_indices:
            raise ValueError(
                f"banda {band!r}: ningún año de test en [{test_start_year}, {test_end_year}] con train<Y >= {min_train_years} años"
            )
        obs = np.empty(len(test_indices), dtype=np.float64)
        crps_by: dict[str, Float1D] = {name: np.empty(len(test_indices), dtype=np.float64) for name in MODEL_NAMES}
        crps_c = np.empty(len(test_indices), dtype=np.float64)
        test_years_list: list[int] = []
        for row_idx, test_idx in enumerate(test_indices):
            test_year = int(years_arr[test_idx])
            rows_by_year = rows_for_split(test_year)
            y_train = target_arr[:test_idx]
            obs[row_idx] = target_arr[test_idx]
            test_years_list.append(test_year)
            for model in MODEL_NAMES:
                x_train = design_for(model, years_arr[:test_idx].tolist(), rows_by_year)
                x_test = design_for(model, [test_year], rows_by_year)[0]
                mu, sigma = _fit_gaussian_ols(x_train, y_train, x_test)
                crps_by[model][row_idx] = crps_gaussian(float(obs[row_idx]), mu, sigma)
            clim_mu, clim_sigma = _climatology_gaussian(y_train)
            crps_c[row_idx] = crps_gaussian(float(obs[row_idx]), clim_mu, clim_sigma)
        test_years_arr: Int1D = np.asarray(test_years_list, dtype=np.int64)
        results[str(band)] = _build_band_result(str(band), test_years_arr, obs, crps_by, crps_c)
    return results


# ---------------------------------------------------------------------------
# Gate pre-registrado
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class GateVerdict:
    """Veredicto del gate para un predictor nuevo (modelo candidato)."""

    model: str
    adopted: bool
    delta_by_band: dict[str, float]
    reason: str


def gate_verdict_for_model(model: str, delta_by_band: Mapping[str, float]) -> GateVerdict:
    """Gate CLIMATE-019: adoptar solo si Δ≥+0.02 en coastal Y forest y savanna no degrada.

    ``delta_by_band`` es ΔCRPSS del candidato contra el incumbente por banda.
    Savanna degrada si Δ < −0.02 (el valor exacto −0.02 no degrada; el
    umbral +0.02 es inclusivo). Faltan bandas o valores no finitos →
    ``ValueError``: sin veredicto no hay adopción silenciosa.
    """
    if model not in CANDIDATE_MODELS:
        raise ValueError(f"el gate solo evalúa candidatos {list(CANDIDATE_MODELS)}, recibido {model!r}")
    missing = [b for b in BAND_ORDER if b not in delta_by_band]
    if missing:
        raise ValueError(f"faltan ΔCRPSS de bandas {missing} para el gate de {model}")
    deltas = {b: float(delta_by_band[b]) for b in BAND_ORDER}
    if not all(np.isfinite(v) for v in deltas.values()):
        raise ValueError(f"ΔCRPSS no finitos para el gate de {model}: {deltas}")
    adopted = True
    fragments: list[str] = []
    for band in ("coastal", "forest"):
        if deltas[band] >= GATE_MIN_DELTA_CRPSS:
            fragments.append(f"{band} {deltas[band]:+.4f} >= +0.02")
        else:
            adopted = False
            fragments.append(f"{band} {deltas[band]:+.4f} < +0.02 (no alcanza el umbral)")
    if deltas["savanna"] < GATE_SAVANNA_MIN_DELTA:
        adopted = False
        fragments.append(f"savanna {deltas['savanna']:+.4f} < -0.02 (degrada: veta la adopción)")
    else:
        fragments.append(f"savanna {deltas['savanna']:+.4f} >= -0.02 (sin degradación)")
    verdict = "ADOPTADO" if adopted else "NO adoptado"
    reason = f"{model}: " + "; ".join(fragments) + f" -> {verdict}"
    return GateVerdict(model=model, adopted=adopted, delta_by_band=deltas, reason=reason)


def gate_verdicts(results_by_band: Mapping[str, BandGradientResult]) -> dict[str, GateVerdict]:
    """Veredicto del gate por predictor candidato, desde los resultados por banda."""
    missing = [b for b in BAND_ORDER if b not in results_by_band]
    if missing:
        raise ValueError(f"faltan resultados de bandas {missing} para aplicar el gate")
    verdicts: dict[str, GateVerdict] = {}
    for model in CANDIDATE_MODELS:
        deltas = {band: float(results_by_band[band].delta_crpps_vs_incumbent[model]) for band in BAND_ORDER}
        verdicts[model] = gate_verdict_for_model(model, deltas)
    return verdicts


# ---------------------------------------------------------------------------
# Fixture sintética etiquetada (demo / tests de maquinaria)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class SyntheticGradientFixture:
    """Datos inventados y etiquetados para demo/tests (NO observaciones)."""

    sst: np.ndarray
    latitudes: Float1D
    longitudes: Float1D
    months: Int1D
    years: Int1D
    oni_monthly: Float1D
    precip_by_band: dict[str, Float1D]
    precip_months: Int1D
    precip_years: Int1D
    annual_years: Int1D
    latent_g: Float1D
    latent_atl: Float1D
    latent_oni: Float1D


# Pesos con los que el latente del gradiente aparece en la SST por mes (ene..dic).
_G_MONTH_WEIGHT = np.array([1.0, 1.0, 0.85, 0.85, 0.8, 0.65, 0.5, 0.5, 0.4, 0.3, 0.6, 0.9])
# Pesos del latente atlántico (ATL3) y ENSO por mes.
_ATL_MONTH_WEIGHT = np.array([0.4, 0.5, 0.65, 0.8, 1.0, 1.0, 0.95, 0.9, 0.7, 0.5, 0.4, 0.4])
_ENSO_MONTH_WEIGHT = np.array([0.9, 0.85, 0.7, 0.7, 0.8, 0.8, 0.85, 0.9, 0.95, 1.0, 1.0, 0.95])

# Respuesta JJAS construida por banda (fracción por unidad de latente G).
_DEMO_RAIN_GAIN: dict[str, float] = {"coastal": 0.20, "forest": 0.16, "savanna": 0.12}
_DEMO_RAIN_BASE: dict[str, float] = {"coastal": 90.0, "forest": 140.0, "savanna": 70.0}


def make_synthetic_gradient_fixture(
    n_years: int = 40,
    *,
    seed: int = 42,
    start_year: int = 1981,
) -> SyntheticGradientFixture:
    """Fixture determinista: un latente anual G que persiste DJF→JJAS en la SST.

    La caja norte recibe ``+0.9·g`` y la sur ``−0.9·g`` (peso mensual
    decreciente tras el invierno); la lluvia JJAS responde a ``g`` por banda.
    Es maquinaria etiquetada: sirve para comprobar que el walk-forward y el
    gate funcionan, no como evidencia sobre datos reales.
    """
    if n_years < 25:
        raise ValueError(f"n_years debe ser ≥ 25 para el walk-forward con min_train=12, recibido {n_years}")
    rng = np.random.default_rng(seed)
    annual_years: Int1D = (start_year + np.arange(n_years)).astype(np.int64)
    latent_g: Float1D = rng.normal(0.0, 1.0, n_years).astype(np.float64)
    latent_atl: Float1D = rng.normal(0.0, 1.0, n_years).astype(np.float64)
    latent_oni: Float1D = rng.normal(0.0, 1.0, n_years).astype(np.float64)

    latitudes: Float1D = np.arange(-10.0, 10.1, 2.5, dtype=np.float64)
    longitudes: Float1D = np.arange(-40.0, 20.1, 5.0, dtype=np.float64)
    months: Int1D = np.tile(np.arange(1, 13), n_years).astype(np.int64)
    years: Int1D = np.repeat(annual_years, 12).astype(np.int64)
    year_idx = np.repeat(np.arange(n_years), 12)
    n_time = 12 * n_years

    # El diciembre de Y calienta el DJF de Y+1: su latente es el del año siguiente.
    season_idx = np.where(months == 12, np.minimum(year_idx + 1, n_years - 1), year_idx)
    g_signal = latent_g[season_idx] * _G_MONTH_WEIGHT[months - 1]
    atl_signal = latent_atl[year_idx] * _ATL_MONTH_WEIGHT[months - 1]

    lat_grid, lon_grid = np.meshgrid(latitudes, longitudes, indexing="ij")
    north_mask = (lat_grid >= 5.0) & (lat_grid <= 10.0) & (lon_grid >= -40.0) & (lon_grid <= -15.0)
    south_mask = (lat_grid >= -10.0) & (lat_grid <= -5.0) & (lon_grid >= -40.0) & (lon_grid <= -15.0)
    atl_mask = (lat_grid >= -3.0) & (lat_grid <= 3.0) & (lon_grid >= -20.0) & (lon_grid <= 0.0)

    month_phase = np.sin(2.0 * np.pi * (months.astype(float) - 3.0) / 12.0)
    clim = 27.0 + 1.4 * month_phase[:, None, None] - 0.05 * np.abs(latitudes)[None, :, None]
    sst = (
        clim
        + (0.9 * g_signal)[:, None, None] * north_mask[None, :, :]
        - (0.9 * g_signal)[:, None, None] * south_mask[None, :, :]
        + (0.8 * atl_signal)[:, None, None] * atl_mask[None, :, :]
        + rng.normal(0.0, 0.15, size=(n_time, latitudes.size, longitudes.size))
    )
    oni_monthly: Float1D = (latent_oni[year_idx] * _ENSO_MONTH_WEIGHT[months - 1] + rng.normal(0.0, 0.3, n_time)).astype(np.float64)

    seasonal = 0.55 + 0.45 * np.sin(2.0 * np.pi * (months.astype(float) - 4.0) / 12.0)
    in_jjas = np.isin(months, np.array(_JJAS_MONTHS))
    precip_by_band: dict[str, Float1D] = {}
    for band in BAND_ORDER:
        base = _DEMO_RAIN_BASE[band]
        gain = np.where(in_jjas, _DEMO_RAIN_GAIN[band] * latent_g[year_idx], 0.0)
        values = base * seasonal * (1.0 + gain) + rng.normal(0.0, base * 0.08, n_time)
        precip_by_band[band] = np.clip(values, 1.0, None).astype(np.float64)

    return SyntheticGradientFixture(
        sst=np.asarray(sst, dtype=float),
        latitudes=latitudes,
        longitudes=longitudes,
        months=months,
        years=years,
        oni_monthly=oni_monthly,
        precip_by_band=precip_by_band,
        precip_months=months.copy(),
        precip_years=years.copy(),
        annual_years=annual_years,
        latent_g=latent_g,
        latent_atl=latent_atl,
        latent_oni=latent_oni,
    )


# ---------------------------------------------------------------------------
# Datos reales locales y CLI
# ---------------------------------------------------------------------------


def default_sst_path(root: Path) -> Path:
    """SST OISST local por defecto: el subset más reciente de ``data/raw/sst/``.

    El periodo se amplía dejando un subset más largo en el directorio (el
    de año final mayor manda); si no hay ninguno se cae al fichero
    declarado por el sidecar de procedencia o al nombre histórico
    1982-2020, como antes.
    """
    sst_dir = root / "data" / "raw" / "sst"
    latest = latest_oistt_file(sst_dir)
    if latest is not None:
        return latest
    sidecar = sst_dir / _PROVENANCE_NAME
    if sidecar.is_file():
        try:
            payload = json.loads(sidecar.read_text(encoding="utf-8"))
            declared = payload.get("file") if isinstance(payload, dict) else None
            if isinstance(declared, str) and declared:
                candidate = sst_dir / declared
                if candidate.is_file():
                    return candidate
        except (OSError, ValueError):
            pass  # se cae a los nombres conocidos/declarados abajo
    known = sst_dir / _DEFAULT_SST_NAME
    if known.is_file():
        return known
    others = sorted(sst_dir.glob("*.nc")) if sst_dir.is_dir() else []
    return others[0] if others else known


def load_sst_provenance(sst_path: Path) -> dict[str, object]:
    """Lee el sidecar de procedencia de la SST ({} si no existe).

    Prioriza el sidecar específico del fichero
    (``<nombre-del-nc>.provenance.json``, p. ej. el del subset ampliado a
    2024) y cae al histórico ``oisst_provenance.json`` del subset
    1982-2020.
    """
    target = Path(sst_path).resolve()
    candidates = (target.with_name(target.stem + ".provenance.json"), target.parent / _PROVENANCE_NAME)
    for sidecar in candidates:
        if not sidecar.is_file():
            continue
        try:
            payload = json.loads(sidecar.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ValueError(f"load_sst_provenance: sidecar ilegible {sidecar}: {exc}") from exc
        if not isinstance(payload, dict):
            raise ValueError(f"load_sst_provenance: el sidecar {sidecar} no es un objeto JSON")
        result: dict[str, object] = payload
        return result
    return {}


def _print_results_table(results: Mapping[str, BandGradientResult]) -> None:
    print("\nTabla ΔCRPSS vs incumbente atl3_oni (tal cual: negativos incluidos, sin barrido):")
    print(f"{'banda':10s} {'modelo':24s} {'CRPSS':>9s} {'ΔCRPSS':>9s} {'CRPS':>10s}")
    for band in BAND_ORDER:
        if band not in results:
            continue
        res = results[band]
        print(f"{band:10s} {'(climatologia)':24s} {'+0.0000':>9s} {'—':>9s} {res.crps_climatology:10.3f}")
        for model in MODEL_NAMES:
            print(
                f"{band:10s} {model:24s} {res.crpss_by_model[model]:+9.4f} "
                f"{res.delta_crpps_vs_incumbent[model]:+9.4f} {res.crps_by_model_mean[model]:10.3f}"
            )
    print("\nGate pre-registrado (Δ≥+0.02 en coastal Y forest, y savanna sin Δ<−0.02):")
    for verdict in gate_verdicts(results).values():
        print(f"  {verdict.reason}")


def _run_real(sst_path: Path | None, cache_dir: Path | None, oni_csv: Path | None) -> int:
    """Experimento E1 con datos locales: OISST + CHIRPS (real_data) + ONI (real_data)."""
    root = Path(__file__).resolve().parents[2]
    sst_file = sst_path if sst_path is not None else default_sst_path(root)
    oni_file = oni_csv if oni_csv is not None else root / "data" / "raw" / "enso" / "oni.csv"
    cache = cache_dir if cache_dir is not None else default_cache_dir()
    for required in (sst_file, oni_file):
        if not required.is_file():
            raise FileNotFoundError(f"--real: falta el fichero de datos: {required}")
    if not cache.is_dir():
        raise FileNotFoundError(f"--real: falta la caché CHIRPS de VAL-003/DATA-011: {cache}")

    provenance = load_sst_provenance(sst_file)
    data = load_oistt_monthly(sst_file)
    first_year = int(data.years.min())
    last_year = int(data.years.max())
    # Ventana de test ampliada al periodo SST observado (hasta 2024): es la
    # condición de reapertura. El gate y sus umbrales no cambian.
    test_end = min(2024, last_year)
    if test_end < 2001:
        raise ValueError(f"--real: la SST local cubre {first_year}-{last_year}; no hay test 2001-2024 evaluable")

    precip = load_real_precip(cache, start=f"{first_year}-01-01", end=f"{test_end}-12-01")
    frame = pd.read_csv(oni_file)
    sst_dates = _dates_from_months_years(_int_1d(data.months, name="months"), _int_1d(data.years, name="years"))
    oni_monthly = align_enso(frame, sst_dates)
    precip_months = np.asarray([int(d.month) for d in precip.dates], dtype=np.int64)
    precip_years = np.asarray([int(d.year) for d in precip.dates], dtype=np.int64)

    print("CLIMATE-019 — gradiente atlántico invernal (E1, datos reales locales, sin red)")
    print(f"Índice de gradiente: {PROXY_LABEL}")
    print(f"SST: {sst_file.name} meses={data.sst.shape[0]} años={first_year}-{last_year} grid={data.sst.shape[1]}x{data.sst.shape[2]}")
    if provenance:
        subset = provenance.get("subset")
        print(f"Procedencia OISST (sidecar): sha256={provenance.get('sha256')} subset={subset}")
    print(f"CHIRPS: caché={cache} años={first_year}-{test_end} meses ausentes={list(precip.missing_months)}")
    print(f"Walk-forward MJ -> JJAS, train<Y, min_train=12 años, test=2001-{test_end} (SST manda el fin)")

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
        min_train_years=12,
        test_start_year=2001,
        test_end_year=test_end,
    )
    for band in BAND_ORDER:
        if band in results:
            res = results[band]
            print(f"[{band}] test={int(res.test_years[0])}-{int(res.test_years[-1])} n_test={res.test_years.size} años={res.test_years.tolist()}")
    _print_results_table(results)
    n_test = int(next(iter(results.values())).test_years.size)
    print(
        f"\nLimitación: n_test={n_test} años por banda y predictores MJ/G correlacionados entre sí; "
        "el gate pre-registrado no cambia al ampliar la ventana."
    )
    return 0


def _run_demo() -> int:
    """Respaldo sintético etiquetado: solo cuando --real no puede correr (ver main)."""
    fixture = make_synthetic_gradient_fixture()
    results = evaluate_observed_walk_forward(
        fixture.sst,
        fixture.latitudes,
        fixture.longitudes,
        fixture.months,
        fixture.years,
        fixture.oni_monthly,
        fixture.precip_by_band,
        fixture.precip_months,
        fixture.precip_years,
        min_train_years=12,
        test_start_year=2001,
        test_end_year=2020,
    )
    print("DEMO SINTETICA — datos inventados y etiquetados, NO una prediccion real")
    print("Motivo de uso: respaldo solo cuando --real no puede correr por falta de datos locales (sin red ni data/raw/).")
    print(f"Índice de gradiente: {PROXY_LABEL}")
    print("Walk-forward MJ -> JJAS sobre fixture con señal G plantada (test=2001-2020):")
    _print_results_table(results)
    print("\nOJO: la fixture lleva la señal construida; no demuestra skill en datos reales.")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m mal_data_climate.ml.atlantic_gradient",
        description="Gradiente atlántico invernal DJF/MAM -> lluvia JJAS por bandas (CLIMATE-019).",
    )
    parser.add_argument("--real", action="store_true", help="experimento con OISST + CHIRPS + ONI locales (sin red)")
    parser.add_argument("--demo", action="store_true", help="demo sintética etiquetada (respaldo solo si --real no puede correr)")
    parser.add_argument("--sst-path", type=Path, default=None, help="NetCDF OISST mensual (defecto: el declarado en data/raw/sst/oisst_provenance.json)")
    parser.add_argument("--cache-dir", type=Path, default=None, help="caché CHIRPS de VAL-003/DATA-011 (defecto: evaluation.real_data.default_cache_dir)")
    parser.add_argument("--oni-csv", type=Path, default=None, help="CSV ONI year,month,oni (defecto: data/raw/enso/oni.csv del repo)")
    args = parser.parse_args(argv)
    if args.real and args.demo:
        print("uso: --real (observada) o --demo (sintética etiquetada), no ambos")
        return 2
    if args.real:
        try:
            return _run_real(args.sst_path, args.cache_dir, args.oni_csv)
        except (FileNotFoundError, ValueError) as exc:
            print(f"error --real: {exc}")
            print("motivo: --real no ha podido correr con los datos locales; --demo es el respaldo sintético etiquetado en ese caso (no evidencia real).")
            return 2
    if args.demo:
        try:
            return _run_demo()
        except ValueError as exc:
            print(f"error --demo: {exc}")
            return 2
    print("uso: --real para el experimento con datos locales; --demo para la demo sintética etiquetada (respaldo si --real no puede correr)")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
