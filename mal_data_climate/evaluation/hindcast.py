"""Hindcast walk-forward con CRPS, skill, calibración PIT y bootstrap por años.

Modelo de hindcast (por bioma, horizonte y origen, todo ajustado solo con
datos ``< origin``):

1. Climatología mensual del periodo de entrenamiento (``MonthClimatology``).
2. Anomalías de entrenamiento respecto a esa climatología.
3. Regresión directa a ``h`` meses: la anomalía objetivo a ``h`` meses se
   predice desde la anomalía y el ENSO observados ``h`` meses antes
   (en el origen, el último dato disponible). Ajuste por mínimos cuadrados
   solo con pares de entrenamiento.
4. Pronóstico gaussiano ``N(mu_model, sigma_model)`` donde ``sigma_model``
   es la desviación típica de los residuos de esa regresión en
   entrenamiento. Referencia: climatología ``N(mu_clim, sigma_clim)`` con
   media/desviación mensuales de entrenamiento.

CRPS gaussiano (forma cerrada): para ``z = (y - mu) / sigma``,

    CRPS = sigma * (z * (2*Phi(z) - 1) + 2*phi(z) - 1/sqrt(pi))

CRPS empírico de ensemble: ``mean|x_i - y| - 0.5 * mean_{i,j}|x_i - x_j|``.

Skill: ``S = 1 - CRPS_model / CRPS_clim`` (por horizonte, bioma y estación).
Calibración: PIT gaussiano ``Phi((y - mu) / sigma)`` e histograma en 10 bins.
Incertidumbre: block bootstrap temporal remuestreando **años** completos
del objetivo (con reemplazo), determinista dada la semilla.

Interfaz para datos reales: :func:`run_hindcast` acepta cualquier
``DatetimeIndex`` mensual y un mapping bioma -> array 1-D de precipitación
(opcionalmente un array ENSO alineado). Sustituir la fixture sintética por
series reales (p. ej. CHIRPS agregado por bioma + ONI) no requiere cambiar
este módulo, solo los arrays de entrada y el valor de ``source`` en el JSON.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .walk_forward import FloatArray, MonthClimatology, generate_origins

__all__ = [
    "ForecastCase",
    "HindcastConfig",
    "HindcastResult",
    "SkillEntry",
    "SyntheticDataset",
    "block_bootstrap_skill_ci",
    "build_demo_payload",
    "crps_ensemble",
    "crps_gaussian",
    "crps_skill",
    "make_synthetic_dataset",
    "pit_gaussian",
    "pit_histogram_counts",
    "pit_histogram_fractions",
    "rebuild_result",
    "run_demo",
    "run_hindcast",
    "season_for_month",
    "synthetic_fixture_sha256",
]

DEFAULT_BIOMES: tuple[str, ...] = ("coastal", "forest", "savanna")
# Parámetros de la fixture sintética por bioma: (base mm/mes, amplitud
# estacional, sensibilidad a ENSO simulado). Solo para la fixture.
_BIOME_PARAMS: dict[str, tuple[float, float, float]] = {
    "coastal": (85.0, 0.45, 0.18),
    "forest": (140.0, 0.35, 0.12),
    "savanna": (65.0, 0.55, 0.28),
}


@dataclass(frozen=True)
class HindcastConfig:
    """Configuración del hindcast (propia y hasheable para el JSON de evidencia)."""

    horizons: tuple[int, ...] = (1, 3, 6, 12, 24)
    min_train_months: int = 120
    origin_step_months: int = 3
    seed: int = 42
    n_boot: int = 200
    boot_seed: int = 20240101
    sigma_floor_mm: float = 1.0
    start: str = "2000-01-01"
    end: str = "2024-12-31"
    biomes: tuple[str, ...] = DEFAULT_BIOMES

    def to_dict(self) -> dict[str, object]:
        return {
            "horizons": list(self.horizons),
            "min_train_months": self.min_train_months,
            "origin_step_months": self.origin_step_months,
            "seed": self.seed,
            "n_boot": self.n_boot,
            "boot_seed": self.boot_seed,
            "sigma_floor_mm": self.sigma_floor_mm,
            "start": self.start,
            "end": self.end,
            "biomes": list(self.biomes),
        }


@dataclass(frozen=True)
class SyntheticDataset:
    """Serie sintética determinista: precipitación mensual por bioma + ENSO simulado."""

    dates: pd.DatetimeIndex
    precip_by_biome: dict[str, FloatArray]
    enso: FloatArray
    biome_names: tuple[str, ...]


@dataclass(frozen=True)
class ForecastCase:
    """Un caso pronóstico (bioma, horizonte, origen) con su verificación."""

    biome: str
    horizon: int
    season: str
    origin_date: pd.Timestamp
    target_date: pd.Timestamp
    target_year: int
    obs: float
    mu_model: float
    sigma_model: float
    mu_clim: float
    sigma_clim: float
    crps_model: float
    crps_clim: float
    pit_model: float


@dataclass(frozen=True)
class SkillEntry:
    """Skill agregada de un grupo (bioma/horizonte[/estación]) con IC bootstrap."""

    biome: str
    horizon: int
    season: str | None
    n: int
    crps_model: float
    crps_clim: float
    skill: float
    ci_low: float
    ci_high: float

    def to_dict(self) -> dict[str, object]:
        return {
            "biome": self.biome,
            "horizon": self.horizon,
            "season": self.season,
            "n": self.n,
            "crps_model": self.crps_model,
            "crps_clim": self.crps_clim,
            "skill": self.skill,
            "ci_low": self.ci_low,
            "ci_high": self.ci_high,
        }


@dataclass(frozen=True)
class HindcastResult:
    cases: tuple[ForecastCase, ...]
    by_biome_horizon: tuple[SkillEntry, ...]
    by_biome_horizon_season: tuple[SkillEntry, ...]
    pit_bin_counts: tuple[int, ...]
    pit_bin_fractions: tuple[float, ...]


# ---------------------------------------------------------------------------
# CRPS, PIT y skill
# ---------------------------------------------------------------------------


def _phi(z: float) -> float:
    """Densidad normal estándar ``phi(z)``."""
    return math.exp(-0.5 * z * z) / math.sqrt(2.0 * math.pi)


def _Phi(z: float) -> float:
    """CDF normal estándar ``Phi(z)`` vía ``math.erf`` (sin dependencia de scipy)."""
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def crps_gaussian(obs: float, mu: float, sigma: float) -> float:
    """CRPS en forma cerrada para un pronóstico gaussiano ``N(mu, sigma)``."""
    if sigma <= 1e-12:
        return abs(obs - mu)
    z = (obs - mu) / sigma
    return float(sigma * (z * (2.0 * _Phi(z) - 1.0) + 2.0 * _phi(z) - 1.0 / math.sqrt(math.pi)))


def crps_ensemble(members: Sequence[float], obs: float) -> float:
    """CRPS empírico de un ensemble discreto.

    ``mean|x_i - y| - 0.5 * mean_{i,j} |x_i - x_j|``. Implementado con
    miembros ordenados (suma ponderada O(n log n) en vez de O(n^2)).
    Un ensemble perfecto (todos los miembros = observación) da CRPS 0.
    """
    if len(members) == 0:
        raise ValueError("crps_ensemble: members vacío")
    x = np.sort(np.asarray(members, dtype=np.float64))
    n = int(x.size)
    term_obs = float(np.mean(np.abs(x - obs)))
    # sum_{i<j} (x_j - x_i) con i en base 1: coef_i = 2i - n - 1.
    idx = np.arange(1, n + 1, dtype=np.float64)
    pair_sum = float(np.sum(x * (2.0 * idx - float(n) - 1.0)))
    mean_pairwise = 2.0 * pair_sum / float(n * n)
    return float(term_obs - 0.5 * mean_pairwise)


def crps_skill(crps_model: float, crps_clim: float) -> float:
    """Skill ``S = 1 - CRPS_model / CRPS_clim`` (0 si la referencia no es positiva)."""
    if crps_clim <= 0.0:
        return 0.0
    return 1.0 - crps_model / crps_clim


def pit_gaussian(obs: float, mu: float, sigma: float) -> float:
    """PIT gaussiano ``Phi((obs - mu) / sigma)``, recortado a [0, 1]."""
    if sigma <= 1e-12:
        if obs > mu:
            return 1.0
        if obs < mu:
            return 0.0
        return 0.5
    return float(min(1.0, max(0.0, _Phi((obs - mu) / sigma))))


def pit_histogram_counts(pits: Sequence[float], n_bins: int = 10) -> tuple[int, ...]:
    """Conteos del histograma PIT en ``n_bins`` bins de [0, 1]."""
    if n_bins < 1:
        raise ValueError(f"n_bins debe ser >= 1, recibido {n_bins}")
    counts = [0] * n_bins
    for pit in pits:
        if not 0.0 <= pit <= 1.0:
            raise ValueError(f"PIT fuera de [0, 1]: {pit}")
        bin_idx = min(int(pit * n_bins), n_bins - 1)
        counts[bin_idx] += 1
    return tuple(counts)


def pit_histogram_fractions(pits: Sequence[float], n_bins: int = 10) -> tuple[float, ...]:
    """Fracciones del histograma PIT (suman 1 si hay observaciones)."""
    counts = pit_histogram_counts(pits, n_bins)
    total = sum(counts)
    if total == 0:
        return tuple(0.0 for _ in counts)
    return tuple(c / total for c in counts)


def season_for_month(month: int) -> str:
    """Estación simplificada para Ghana: húmeda = may-oct, seca = resto."""
    if not 1 <= month <= 12:
        raise ValueError(f"mes fuera de rango [1, 12]: {month}")
    return "wet" if 5 <= month <= 10 else "dry"


# ---------------------------------------------------------------------------
# Block bootstrap temporal (bloques = años del objetivo)
# ---------------------------------------------------------------------------


def block_bootstrap_skill_ci(
    crps_model: Sequence[float],
    crps_clim: Sequence[float],
    years: Sequence[int],
    *,
    seed: int = 0,
    n_boot: int = 200,
) -> tuple[float, float]:
    """IC (2.5%, 97.5%) del skill por block bootstrap remuestreando años.

    Cada réplica remuestrea con reemplazo los años del objetivo y pesa los
    casos por cuántas veces aparece su año. Determinista dada ``seed``.
    """
    if not (len(crps_model) == len(crps_clim) == len(years)):
        raise ValueError("block_bootstrap_skill_ci: longitudes distintas")
    if len(years) == 0:
        raise ValueError("block_bootstrap_skill_ci: sin casos")
    if n_boot < 1:
        raise ValueError(f"n_boot debe ser >= 1, recibido {n_boot}")
    model_arr = np.asarray(crps_model, dtype=np.float64)
    clim_arr = np.asarray(crps_clim, dtype=np.float64)
    years_arr = np.asarray(years, dtype=np.int64)
    unique_years = np.unique(years_arr)
    case_year_idx = np.searchsorted(unique_years, years_arr)
    rng = np.random.default_rng(seed)
    skills: list[float] = []
    for _ in range(n_boot):
        sampled_idx = rng.integers(0, len(unique_years), size=len(unique_years))
        counts_per_year = np.bincount(sampled_idx, minlength=len(unique_years)).astype(np.float64)
        weights = counts_per_year[case_year_idx]
        total_w = float(np.sum(weights))
        if total_w <= 0.0:
            continue
        mean_model = float(np.sum(weights * model_arr) / total_w)
        mean_clim = float(np.sum(weights * clim_arr) / total_w)
        skills.append(crps_skill(mean_model, mean_clim))
    if not skills:
        return (0.0, 0.0)
    low, high = np.percentile(np.asarray(skills, dtype=np.float64), [2.5, 97.5])
    return (float(low), float(high))


# ---------------------------------------------------------------------------
# Fixture sintética determinista (estacionalidad + ENSO simulado)
# ---------------------------------------------------------------------------


def make_synthetic_dataset(
    *,
    seed: int = 42,
    start: str = "2000-01-01",
    end: str = "2024-12-31",
    biomes: tuple[str, ...] = DEFAULT_BIOMES,
) -> SyntheticDataset:
    """Serie larga sintética determinista con estacionalidad y ENSO simulado.

    ENSO: oscilación casi periódica (periodos 54 y 31 meses) + ruido,
    escalado por una constante teórica (sin estadísticos muestrales de la
    serie completa, para que ni la generación de la fixture use futuro).
    Precipitación por bioma:
    base x factor estacional x ``exp(sensibilidad*ENSO + ruido)`` con una
    leve tendencia, recortada a valores positivos. Determinista por
    ``seed`` (``numpy.random.default_rng``).
    """
    dates = pd.date_range(start=start, end=end, freq="MS")
    n = len(dates)
    if n == 0:
        raise ValueError("make_synthetic_dataset: rango de fechas vacío")
    unknown = [b for b in biomes if b not in _BIOME_PARAMS]
    if unknown:
        raise ValueError(f"make_synthetic_dataset: biomas sin parámetros: {unknown}")
    rng = np.random.default_rng(seed)
    t = np.arange(n, dtype=np.float64)
    enso_raw = 1.2 * np.sin(2.0 * math.pi * t / 54.0 + 0.7) + 0.6 * np.sin(2.0 * math.pi * t / 31.0 + 2.0) + rng.normal(0.0, 0.35, size=n)
    # Escala teórica: Var(sin) ~ 1/2 por oscilador + Var(ruido); sin usar
    # estadísticos muestrales de la serie completa.
    enso_scale = math.sqrt(0.5 * (1.2**2 + 0.6**2) + 0.35**2)
    enso_arr: FloatArray = (enso_raw / enso_scale).astype(np.float64)
    months = np.array([int(m) for m in dates.month], dtype=np.float64)
    years_elapsed = t / 12.0
    precip_by_biome: dict[str, FloatArray] = {}
    for biome in biomes:
        base, amplitude, sensitivity = _BIOME_PARAMS[biome]
        seasonal = 1.0 + amplitude * np.sin(2.0 * math.pi * (months - 5.0) / 12.0)
        noise = rng.normal(0.0, 0.28, size=n)
        log_factor = sensitivity * enso_arr + noise + 0.003 * years_elapsed
        values = np.clip(base * seasonal * np.exp(log_factor), 0.5, None)
        precip_by_biome[biome] = values.astype(np.float64)
    return SyntheticDataset(dates=dates, precip_by_biome=precip_by_biome, enso=enso_arr, biome_names=tuple(biomes))


def synthetic_fixture_sha256(dataset: SyntheticDataset) -> str:
    """SHA-256 canónico de la fixture (fechas ISO + arrays float64 little-endian)."""
    hasher = hashlib.sha256()
    hasher.update(",".join(d.strftime("%Y-%m-%d") for d in dataset.dates).encode("utf-8"))
    for biome in dataset.biome_names:
        hasher.update(biome.encode("utf-8"))
        hasher.update(dataset.precip_by_biome[biome].astype("<f8", copy=False).tobytes())
    hasher.update(dataset.enso.astype("<f8", copy=False).tobytes())
    return hasher.hexdigest()


def _config_sha256(config: HindcastConfig) -> str:
    canonical = json.dumps(config.to_dict(), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Hindcast walk-forward
# ---------------------------------------------------------------------------


def _fit_direct_model(train_anom: FloatArray, train_enso: FloatArray | None, horizon: int) -> tuple[float, float, float]:
    """Regresión directa a ``horizon`` meses: (coef_anomalía, coef_enso, sigma_residuo).

    Pares de entrenamiento: objetivo ``anom[t]``, predictores en ``t-h``.
    Solo filas de entrenamiento; en el origen se aplica a ``t-h = origin-1``.
    """
    n = len(train_anom)
    if n <= horizon + 2:
        sigma0 = float(np.std(train_anom)) if n > 1 else 0.0
        return (0.0, 0.0, sigma0)
    y = train_anom[horizon:]
    lag_anom = train_anom[: n - horizon]
    if train_enso is None:
        design = lag_anom.reshape(-1, 1)
    else:
        design = np.column_stack([lag_anom, train_enso[: n - horizon]])
    coef, _residuals, _rank, _sv = np.linalg.lstsq(design, y, rcond=None)
    residuals = y - design @ coef
    sigma = float(np.sqrt(np.mean(residuals * residuals)))
    coef_anom = float(coef[0])
    coef_enso = float(coef[1]) if train_enso is not None and len(coef) > 1 else 0.0
    return (coef_anom, coef_enso, sigma)


def _validate_series_inputs(
    dates: pd.DatetimeIndex,
    values_by_biome: Mapping[str, Sequence[float] | FloatArray],
    enso: Sequence[float] | FloatArray | None,
    config: HindcastConfig,
) -> dict[str, FloatArray]:
    if len(dates) == 0:
        raise ValueError("run_hindcast: fechas vacías")
    if not dates.is_monotonic_increasing:
        raise ValueError("run_hindcast: las fechas deben ser crecientes")
    if len(values_by_biome) == 0:
        raise ValueError("run_hindcast: values_by_biome vacío")
    max_horizon = max(config.horizons)
    if len(dates) < config.min_train_months + max_horizon:
        raise ValueError(f"run_hindcast: {len(dates)} fechas < min_train_months + max_horizon = {config.min_train_months + max_horizon}")
    converted: dict[str, FloatArray] = {}
    for biome, values in values_by_biome.items():
        arr = np.asarray(values, dtype=np.float64)
        if arr.ndim != 1 or len(arr) != len(dates):
            raise ValueError(f"run_hindcast[{biome}]: se esperaba array 1-D de longitud {len(dates)}, recibido shape={arr.shape}")
        if not bool(np.all(np.isfinite(arr))):
            raise ValueError(f"run_hindcast[{biome}]: values contiene NaN o infinitos")
        converted[biome] = arr
    if enso is not None:
        enso_arr = np.asarray(enso, dtype=np.float64)
        if enso_arr.ndim != 1 or len(enso_arr) != len(dates):
            raise ValueError(f"run_hindcast[enso]: se esperaba array 1-D de longitud {len(dates)}, recibido shape={enso_arr.shape}")
        if not bool(np.all(np.isfinite(enso_arr))):
            raise ValueError("run_hindcast[enso]: contiene NaN o infinitos")
    return converted


def run_hindcast(
    dates: pd.DatetimeIndex,
    values_by_biome: Mapping[str, Sequence[float] | FloatArray],
    enso: Sequence[float] | FloatArray | None = None,
    config: HindcastConfig | None = None,
) -> HindcastResult:
    """Corre el hindcast walk-forward sobre series mensuales por bioma.

    Esta es la interfaz para datos reales: pasar las series mensuales
    (p. ej. precipitación CHIRPS agregada por bioma) y, opcionalmente, el
    índice ENSO alineado por fecha. Nada de la lógica depende de que la
    fuente sea sintética.
    """
    cfg = config if config is not None else HindcastConfig()
    if len(cfg.horizons) == 0:
        raise ValueError("run_hindcast: horizons vacío")
    values_map = _validate_series_inputs(dates, values_by_biome, enso, cfg)
    enso_arr: FloatArray | None = np.asarray(enso, dtype=np.float64) if enso is not None else None
    n_obs = len(dates)
    origins = list(generate_origins(n_obs, min_train=cfg.min_train_months, max_horizon=max(cfg.horizons), step=cfg.origin_step_months))
    cases: list[ForecastCase] = []
    for biome, values in values_map.items():
        for origin in origins:
            # Todo lo que sigue usa solo values[:origin] / fechas[:origin].
            climatology = MonthClimatology.fit(dates[:origin], values[:origin])
            train_anom = values[:origin] - climatology.predict_means(dates[:origin])
            train_enso = enso_arr[:origin] if enso_arr is not None else None
            last_anom = float(train_anom[-1])
            last_enso = float(train_enso[-1]) if train_enso is not None else 0.0
            for horizon in cfg.horizons:
                target_idx = origin + horizon - 1
                target_date = dates[target_idx]
                target_month = int(target_date.month)
                coef_anom, coef_enso, sigma_fit = _fit_direct_model(train_anom, train_enso, horizon)
                mu_clim = climatology.mean_for_month(target_month)
                sigma_clim = max(climatology.std_for_month(target_month), cfg.sigma_floor_mm)
                mu_model = max(mu_clim + coef_anom * last_anom + coef_enso * last_enso, 0.0)
                sigma_model = max(sigma_fit, cfg.sigma_floor_mm)
                obs = float(values[target_idx])
                cases.append(
                    ForecastCase(
                        biome=biome,
                        horizon=horizon,
                        season=season_for_month(target_month),
                        origin_date=dates[origin],
                        target_date=target_date,
                        target_year=int(target_date.year),
                        obs=obs,
                        mu_model=float(mu_model),
                        sigma_model=float(sigma_model),
                        mu_clim=float(mu_clim),
                        sigma_clim=float(sigma_clim),
                        crps_model=crps_gaussian(obs, float(mu_model), float(sigma_model)),
                        crps_clim=crps_gaussian(obs, float(mu_clim), float(sigma_clim)),
                        pit_model=pit_gaussian(obs, float(mu_model), float(sigma_model)),
                    )
                )
    by_bh = _skill_entries(cases, group_by_season=False, config=cfg)
    by_bhs = _skill_entries(cases, group_by_season=True, config=cfg)
    pits = [c.pit_model for c in cases]
    counts = pit_histogram_counts(pits)
    total = sum(counts)
    fractions = tuple(c / total for c in counts) if total > 0 else tuple(0.0 for _ in counts)
    return HindcastResult(cases=tuple(cases), by_biome_horizon=by_bh, by_biome_horizon_season=by_bhs, pit_bin_counts=counts, pit_bin_fractions=fractions)


def _skill_entries(cases: Sequence[ForecastCase], *, group_by_season: bool, config: HindcastConfig) -> tuple[SkillEntry, ...]:
    keys: list[tuple[str, int, str | None]] = []
    grouped: dict[tuple[str, int, str | None], list[ForecastCase]] = {}
    for case in cases:
        key: tuple[str, int, str | None] = (case.biome, case.horizon, case.season if group_by_season else None)
        grouped.setdefault(key, []).append(case)
    keys = sorted(grouped.keys(), key=lambda k: (k[0], k[1], k[2] or ""))
    entries: list[SkillEntry] = []
    for biome, horizon, season in keys:
        group = grouped[(biome, horizon, season)]
        model_vals = [c.crps_model for c in group]
        clim_vals = [c.crps_clim for c in group]
        years = [c.target_year for c in group]
        mean_model = float(np.mean(np.asarray(model_vals, dtype=np.float64)))
        mean_clim = float(np.mean(np.asarray(clim_vals, dtype=np.float64)))
        ci_low, ci_high = block_bootstrap_skill_ci(model_vals, clim_vals, years, seed=config.boot_seed, n_boot=config.n_boot)
        entries.append(
            SkillEntry(
                biome=biome,
                horizon=horizon,
                season=season,
                n=len(group),
                crps_model=mean_model,
                crps_clim=mean_clim,
                skill=crps_skill(mean_model, mean_clim),
                ci_low=ci_low,
                ci_high=ci_high,
            )
        )
    return tuple(entries)


def rebuild_result(cases: Sequence[ForecastCase], config: HindcastConfig | None = None) -> HindcastResult:
    """Reconstruye un :class:`HindcastResult` (skill, PIT) desde casos dados.

    Permite filtrar casos (p. ej. objetivos imputados en datos reales, ver
    ``real_data.filter_imputed_cases``) y recalcular las entradas agregadas
    con la misma lógica que :func:`run_hindcast`, sin repetir la validación
    de series ni reemitir pronósticos.
    """
    cfg = config if config is not None else HindcastConfig()
    case_list = tuple(cases)
    by_bh = _skill_entries(case_list, group_by_season=False, config=cfg)
    by_bhs = _skill_entries(case_list, group_by_season=True, config=cfg)
    counts = pit_histogram_counts([c.pit_model for c in case_list])
    total = sum(counts)
    fractions = tuple(c / total for c in counts) if total > 0 else tuple(0.0 for _ in counts)
    return HindcastResult(cases=case_list, by_biome_horizon=by_bh, by_biome_horizon_season=by_bhs, pit_bin_counts=counts, pit_bin_fractions=fractions)


# ---------------------------------------------------------------------------
# Demo: hindcast sobre la fixture sintética -> JSON de evidencia honesto
# ---------------------------------------------------------------------------


def build_demo_payload(config: HindcastConfig | None = None) -> dict[str, object]:
    """Ejecuta el hindcast fixture y construye el payload del JSON.

    El payload se etiqueta siempre ``source: "synthetic_fixture"``: la
    fixture es sintética (ver ``make_synthetic_dataset``) aunque el fichero
    de salida se llame ``baseline_metrics_real.json`` por el contrato
    VAL-001. Para datos reales habría que ejecutar :func:`run_hindcast`
    con arrays reales y construir el payload con su procedencia.
    """
    cfg = config if config is not None else HindcastConfig()
    dataset = make_synthetic_dataset(
        seed=cfg.seed,
        start=cfg.start,
        end=cfg.end,
        biomes=cfg.biomes,
    )
    result = run_hindcast(dataset.dates, dataset.precip_by_biome, dataset.enso, cfg)
    origins = list(generate_origins(len(dataset.dates), min_train=cfg.min_train_months, max_horizon=max(cfg.horizons), step=cfg.origin_step_months))
    all_model = [c.crps_model for c in result.cases]
    all_clim = [c.crps_clim for c in result.cases]
    all_years = [c.target_year for c in result.cases]
    overall_model = float(np.mean(np.asarray(all_model, dtype=np.float64))) if all_model else 0.0
    overall_clim = float(np.mean(np.asarray(all_clim, dtype=np.float64))) if all_clim else 0.0
    overall_low, overall_high = block_bootstrap_skill_ci(all_model, all_clim, all_years, seed=cfg.boot_seed, n_boot=cfg.n_boot)
    first_origin = dataset.dates[origins[0]] if origins else dataset.dates[0]
    last_origin = dataset.dates[origins[-1]] if origins else dataset.dates[0]
    bin_edges = [round(i / 10.0, 2) for i in range(11)]
    payload: dict[str, object] = {
        "source": "synthetic_fixture",
        "note": (
            "Fixture sintetica determinista (estacionalidad + ENSO simulado, seed en config). "
            "NO son datos reales CHIRPS/ERA5/ENSO/DEM/GSW: el manifest declara esas fuentes "
            "pero los ficheros .nc/.tif/.csv no estan presentes en el repo en el momento de "
            "generar este JSON (solo cache parcial CHIRPS y parquet sintetico previo). "
            "El nombre baseline_metrics_real.json viene del contrato VAL-001 y no implica "
            "fuente real. Para datos reales: run_hindcast(fechas, precip_por_bioma, enso) "
            "sin cambiar el pipeline."
        ),
        "n_fechas": int(len(dataset.dates)),
        "date_start": dataset.dates[0].strftime("%Y-%m-%d"),
        "date_end": dataset.dates[-1].strftime("%Y-%m-%d"),
        "biomes": list(dataset.biome_names),
        "fixture_sha256": synthetic_fixture_sha256(dataset),
        "config_sha256": _config_sha256(cfg),
        "config": cfg.to_dict(),
        "train_eval": {
            "min_train_months": cfg.min_train_months,
            "first_origin_date": first_origin.strftime("%Y-%m-%d"),
            "last_origin_date": last_origin.strftime("%Y-%m-%d"),
            "first_target_date": dataset.dates[origins[0]].strftime("%Y-%m-%d") if origins else None,
            "last_target_date": dataset.dates[min(origins[-1] + max(cfg.horizons) - 1, len(dataset.dates) - 1)].strftime("%Y-%m-%d") if origins else None,
            "n_origins": len(origins),
            "n_cases": len(result.cases),
            "rule": "train = fechas < origin; eval = fechas >= origin (estricto, sin fuga)",
        },
        "overall": {
            "n": len(result.cases),
            "crps_model": overall_model,
            "crps_clim": overall_clim,
            "skill": crps_skill(overall_model, overall_clim),
            "ci_low": overall_low,
            "ci_high": overall_high,
        },
        "by_biome_horizon": [entry.to_dict() for entry in result.by_biome_horizon],
        "by_biome_horizon_season": [entry.to_dict() for entry in result.by_biome_horizon_season],
        "calibration_pit_histogram_10bins": {
            "bin_edges": bin_edges,
            "counts": list(result.pit_bin_counts),
            "fractions": list(result.pit_bin_fractions),
            "interpretation": "PIT uniforme = calibracion perfecta; se espera U para infra-dispersion y campana para sobre-dispersion",
        },
        "horizons_months": list(cfg.horizons),
        "skill_definition": "S = 1 - CRPS_model / CRPS_clim",
    }
    return payload


def run_demo(out_path: Path | None = None, config: HindcastConfig | None = None) -> dict[str, object]:
    """Genera el JSON de la demo sintética en ``out_path`` (crea directorios)."""
    payload = build_demo_payload(config)
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    return payload


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="VAL-001: hindcast walk-forward (demo sobre fixture sintetica)")
    parser.add_argument("--demo", action="store_true", help="ejecutar el hindcast fixture y escribir el JSON")
    parser.add_argument("--out", type=Path, default=None, help="ruta del JSON (defecto: models/baseline_metrics_real.json)")
    args = parser.parse_args(argv)
    if not args.demo:
        parser.print_help()
        return 2
    out_path = args.out
    if out_path is None:
        out_path = Path(__file__).resolve().parents[2] / "models" / "baseline_metrics_real.json"
    payload = run_demo(out_path)
    overall = payload["overall"]
    if isinstance(overall, dict):
        print(f"source={payload['source']} n_fechas={payload['n_fechas']} overall_skill={float(overall.get('skill', 0.0)):.4f}")
    print(f"escrito: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
