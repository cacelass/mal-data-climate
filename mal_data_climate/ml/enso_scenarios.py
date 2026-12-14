"""Escenarios ENSO a 24 meses: incertidumbre de fase, no una fase «cierta».

El problema que resuelve este módulo: a horizontes de 12-24 meses la fase
ENSO futura (El Niño / Neutral / La Niña) no se conoce. Propagar *una* fase
como si fuera cierta —«en 18 meses habrá El Niño, luego precipitación X»—
es falsa precisión. En su lugar:

1. Se clasifica la fase actual desde el ONI (Oceanic Niño Index).
2. Se estima una matriz de transición de fases desde una serie histórica.
3. Se generan *muchas* trayectorias de fases a 24 meses (Monte Carlo con
   semilla fija) y se resume la incertidumbre como probabilidades de
   escenario (frecuencia de trayectorias dominadas por cada fase).
4. Cada trayectoria se propaga a precipitación por celda/bioma en un
   *ensemble de ensembles*: por cada trayectoria de fase hay varios
   miembros climáticos. Dentro de un miembro, todas las celdas comparten
   el mismo escenario de fase y el mismo factor temporal (ruido común),
   que es lo que da coherencia espacial al conjunto.
5. El skill frente a climatología se evalúa por horizontes (1-3, 3-12,
   12-24 meses): debe decaer con el horizonte, porque la información de
   la fase actual se diluye en la matriz de transición.

Esto es un modelo de *proyección condicional* (>12 meses): las
probabilidades describen escenarios plausibles condicionados al estado
actual, no una predicción de lo que ocurrirá. Ver
``docs/references/09-enso-24m.md``.

    python -m mal_data_climate.ml.enso_scenarios --demo
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import IntEnum

import numpy as np


class EnsoPhase(IntEnum):
    """Fase ENSO. El orden numérico es el de la matriz de transición."""

    LA_NINA = 0
    NEUTRAL = 1
    EL_NINO = 2

    @property
    def label(self) -> str:
        """Nombre legible de la fase."""
        return {EnsoPhase.LA_NINA: "La Niña", EnsoPhase.NEUTRAL: "Neutral", EnsoPhase.EL_NINO: "El Niño"}[self]

    @classmethod
    def from_code(cls, code: int) -> EnsoPhase:
        """Fase desde su código entero (0=La Niña, 1=Neutral, 2=El Niño)."""
        return cls(int(code))


@dataclass(frozen=True)
class EnsoThresholds:
    """Umbrales del ONI que definen las fases (configurables).

    Por defecto el criterio clásico de NOAA: El Niño si ONI ≥ +0.5,
    La Niña si ONI ≤ −0.5, Neutral en medio.
    """

    el_nino_min: float = 0.5
    la_nina_max: float = -0.5

    def __post_init__(self) -> None:
        if not (np.isfinite(self.el_nino_min) and np.isfinite(self.la_nina_max)):
            raise ValueError("los umbrales ONI deben ser finitos")
        if not self.la_nina_max < self.el_nino_min:
            raise ValueError(f"se requiere la_nina_max < el_nino_min, recibido ({self.la_nina_max}, {self.el_nino_min})")


DEFAULT_THRESHOLDS = EnsoThresholds()

#: Ventanas de evaluación por horizonte (etiqueta, primer mes, último mes;
#: meses 1-based inclusivos, partición sin solapes de los leads 1..24).
DEFAULT_HORIZON_WINDOWS: tuple[tuple[str, int, int], ...] = (
    ("1-3", 1, 3),
    ("3-12", 4, 12),
    ("12-24", 13, 24),
)

#: Factores de fase por bioma *ilustrativos* (sin calibrar): multiplican la
#: climatología mensual del bioma según la fase ENSO del mes. Sustituir por
#: valores estimados de datos reales antes de cualquier uso operativo.
DEFAULT_BIOME_FACTORS: dict[str, dict[EnsoPhase, float]] = {
    "savanna": {EnsoPhase.LA_NINA: 0.75, EnsoPhase.NEUTRAL: 1.0, EnsoPhase.EL_NINO: 1.25},
    "semi_arid": {EnsoPhase.LA_NINA: 0.6, EnsoPhase.NEUTRAL: 1.0, EnsoPhase.EL_NINO: 1.4},
    "rainforest": {EnsoPhase.LA_NINA: 0.9, EnsoPhase.NEUTRAL: 1.0, EnsoPhase.EL_NINO: 1.1},
}


# ---------------------------------------------------------------------------
# Clasificación de fase desde el ONI
# ---------------------------------------------------------------------------


def classify_enso_phase(oni: float, thresholds: EnsoThresholds = DEFAULT_THRESHOLDS) -> EnsoPhase:
    """Clasifica un valor ONI en fase ENSO (Niño ≥ umbral, Niña ≤ umbral)."""
    if not np.isfinite(oni):
        raise ValueError(f"ONI no finito: {oni!r}")
    if oni >= thresholds.el_nino_min:
        return EnsoPhase.EL_NINO
    if oni <= thresholds.la_nina_max:
        return EnsoPhase.LA_NINA
    return EnsoPhase.NEUTRAL


def classify_enso_phases(oni_series: np.ndarray, thresholds: EnsoThresholds = DEFAULT_THRESHOLDS) -> np.ndarray:
    """Clasifica una serie ONI; devuelve códigos enteros (ver EnsoPhase)."""
    oni = np.asarray(oni_series, dtype=float)
    if oni.ndim != 1:
        raise ValueError(f"se esperaba una serie ONI 1D, recibido shape {oni.shape}")
    if not np.all(np.isfinite(oni)):
        raise ValueError("la serie ONI contiene valores no finitos")
    codes = np.full(oni.shape, int(EnsoPhase.NEUTRAL), dtype=np.int64)
    codes[oni >= thresholds.el_nino_min] = int(EnsoPhase.EL_NINO)
    codes[oni <= thresholds.la_nina_max] = int(EnsoPhase.LA_NINA)
    return codes


# ---------------------------------------------------------------------------
# Matriz de transición entre fases
# ---------------------------------------------------------------------------


def validate_transition_matrix(matrix: np.ndarray, *, tol: float = 1e-6) -> np.ndarray:
    """Valida una matriz de transición 3×3 y la devuelve como float.

    Exige forma (3, 3), entradas finitas y ≥ 0, y que cada fila sume 1
    (tolerancia ``tol``). Lanza ValueError en caso contrario.
    """
    probs = np.asarray(matrix, dtype=float)
    if probs.shape != (3, 3):
        raise ValueError(f"la matriz de transición debe ser 3×3, recibido shape {probs.shape}")
    if not np.all(np.isfinite(probs)):
        raise ValueError("la matriz de transición contiene valores no finitos")
    if np.any(probs < 0):
        raise ValueError("la matriz de transición contiene probabilidades negativas")
    row_sums = probs.sum(axis=1)
    if np.any(np.abs(row_sums - 1.0) > tol):
        raise ValueError(f"cada fila debe sumar 1, sumas: {row_sums}")
    return probs.copy()


def estimate_transition_matrix(phases: Sequence[int] | np.ndarray, *, alpha: float = 1.0) -> np.ndarray:
    """Estima P(fase_{t+1} | fase_t) contando transiciones de una serie.

    Función pura: mismos inputs → misma matriz, sin estado global.

    Suavizado Dirichlet: con pseudoconteos ``alpha`` por celda (prior
    Dirichlet(alpha, alpha, alpha) por fila, ``alpha=1`` es Laplace),

        P_ij = (C_ij + alpha) / (Σ_j C_ij + 3·alpha)

    Una fila nunca observada queda uniforme (1/3, 1/3, 1/3) en vez de
    infinita/indefinida. ``alpha`` debe ser > 0.
    """
    if not np.isfinite(alpha) or alpha <= 0:
        raise ValueError(f"alpha (pseudoconteo Dirichlet) debe ser > 0, recibido {alpha}")
    codes = _as_code_array(np.asarray(phases), ndim=1)
    if codes.size < 2:
        raise ValueError("se necesitan al menos 2 fases para contar una transición")
    flat = codes[:-1] * 3 + codes[1:]
    counts = np.bincount(flat, minlength=9).reshape(3, 3).astype(float)
    smoothed = counts + alpha
    probs = smoothed / smoothed.sum(axis=1, keepdims=True)
    return validate_transition_matrix(probs)


def _as_code_array(values: np.ndarray, *, ndim: int) -> np.ndarray:
    """Convierte a int64 validando rango de códigos de fase y dimensionalidad."""
    arr = np.asarray(values)
    if arr.ndim != ndim:
        raise ValueError(f"se esperaba un array {ndim}D, recibido shape {arr.shape}")
    as_float = arr.astype(float)
    if not np.all(np.isfinite(as_float)) or not np.all(as_float == np.round(as_float)):
        raise ValueError("los códigos de fase deben ser enteros finitos")
    codes = as_float.astype(np.int64)
    if codes.size and (codes.min() < 0 or codes.max() > 2):
        raise ValueError(f"los códigos de fase deben estar en [0, 2], recibido rango [{codes.min()}, {codes.max()}]")
    return codes


# ---------------------------------------------------------------------------
# Trayectorias de fase y probabilidades de escenario
# ---------------------------------------------------------------------------


def generate_phase_trajectories(
    current_phase: EnsoPhase | int,
    transition_matrix: np.ndarray,
    *,
    n_trajectories: int = 200,
    horizon_months: int = 24,
    seed: int = 42,
) -> np.ndarray:
    """Genera ``n_trajectories`` trayectorias de fases a ``horizon_months``.

    Cada fila es una trayectoria (sin el mes 0): la columna t es la fase
    muestreada en el mes t+1 encadenando la matriz de transición desde
    ``current_phase``. Muestreo por CDF inversa con ``default_rng(seed)``:
    determinista para una semilla dada.
    """
    probs = validate_transition_matrix(transition_matrix)
    current = int(current_phase)
    if current not in (0, 1, 2):
        raise ValueError(f"current_phase debe ser 0, 1 o 2, recibido {current}")
    if n_trajectories < 1:
        raise ValueError(f"n_trajectories debe ser ≥ 1, recibido {n_trajectories}")
    if horizon_months < 1:
        raise ValueError(f"horizon_months debe ser ≥ 1, recibido {horizon_months}")

    rng = np.random.default_rng(seed)
    cdf = np.cumsum(probs, axis=1)
    cdf[:, -1] = 1.0
    states = np.full(n_trajectories, current, dtype=np.int64)
    trajectories = np.empty((n_trajectories, horizon_months), dtype=np.int64)
    for t in range(horizon_months):
        draws = rng.random(n_trajectories)
        states = np.sum(draws[:, None] >= cdf[states], axis=1).astype(np.int64)
        np.clip(states, 0, 2, out=states)
        trajectories[:, t] = states
    return trajectories


def scenario_probabilities(trajectories: np.ndarray) -> dict[EnsoPhase, float]:
    """Probabilidad de cada escenario = frecuencia de trayectorias dominantes.

    Una trayectoria está «dominada» por su fase modal (la más frecuente en
    sus 24 meses). En empate gana el primer estado en el orden
    La Niña < Neutral < El Niño (``argmax``), convención determinista.
    Las tres probabilidades suman 1.
    """
    traj = _as_code_array(np.asarray(trajectories), ndim=2)
    if traj.size == 0:
        raise ValueError("se necesitan trayectorias no vacías")
    counts = np.stack([(traj == code).sum(axis=1) for code in range(3)], axis=1)
    dominant = np.argmax(counts, axis=1)
    freq = np.bincount(dominant, minlength=3).astype(float) / traj.shape[0]
    return {phase: float(freq[int(phase)]) for phase in EnsoPhase}


# ---------------------------------------------------------------------------
# Propagación a precipitación (ensemble de ensembles, coherente en espacio)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class EnsemblePrecipitation:
    """Ensemble de precipitación mensual por celda.

    ``precipitation`` tiene forma (miembros, celdas, meses). El miembro
    ``m`` pertenece a la trayectoria de fase ``member_trajectory[m]``;
    miembros de la misma trayectoria comparten escenario de fase pero
    tienen ruido climático independiente.
    """

    precipitation: np.ndarray
    cell_biomes: tuple[str, ...]
    member_trajectory: np.ndarray
    phase_trajectories: np.ndarray

    @property
    def n_members(self) -> int:
        return int(self.precipitation.shape[0])

    @property
    def n_cells(self) -> int:
        return int(self.precipitation.shape[1])

    @property
    def horizon_months(self) -> int:
        return int(self.precipitation.shape[2])


def _factor_vector(factors: Mapping[str, Mapping[EnsoPhase, float]], biome: str) -> np.ndarray:
    if biome not in factors:
        raise ValueError(f"sin tabla de factores para el bioma {biome!r}")
    table = factors[biome]
    missing = [phase.label for phase in EnsoPhase if phase not in table]
    if missing:
        raise ValueError(f"factores incompletos para {biome!r}, faltan fases: {missing}")
    vector = np.array([float(table[phase]) for phase in EnsoPhase], dtype=float)
    if not np.all(np.isfinite(vector)) or np.any(vector < 0):
        raise ValueError(f"los factores de {biome!r} deben ser finitos y ≥ 0: {vector}")
    return vector


def _lognormal_mean1(rng: np.random.Generator, sigma: float, shape: tuple[int, ...]) -> np.ndarray:
    """Ruido multiplicativo lognormal de media 1 (sigma=0 → unos)."""
    if sigma == 0.0:
        return np.ones(shape)
    return np.exp(rng.normal(loc=-0.5 * sigma**2, scale=sigma, size=shape))


def propagate_precipitation(
    phase_trajectories: np.ndarray,
    cell_biomes: Sequence[str],
    biome_climatology: Mapping[str, float],
    biome_factors: Mapping[str, Mapping[EnsoPhase, float]],
    *,
    members_per_trajectory: int = 4,
    common_noise_cv: float = 0.20,
    cell_noise_cv: float = 0.05,
    seed: int = 42,
) -> EnsemblePrecipitation:
    """Propaga trayectorias de fase a precipitación por celda.

    Para cada trayectoria de fase y cada miembro climático de esa
    trayectoria, y para cada celda:

        precip(m, celda, t) = climatología[bioma] × factor[bioma, fase_t]
                              × ruido_común(m, t) × ruido_celda(m, celda, t)

    Coherencia espacial: el escenario de fase (trayectoria) y el factor
    temporal ``ruido_común(m, t)`` son *los mismos* para todas las celdas
    de un miembro; ``ruido_celda`` (pequeño, ``cell_noise_cv``) es la única
    parte independiente por celda. Dos celdas del mismo miembro están por
    tanto fuertemente correlacionadas en el tiempo; dos celdas de miembros
    de trayectorias distintas, no.

    Los ruidos son lognormales de media 1 con σ ≈ CV («cv» aproximado para
    σ pequeño). Determinista para semilla dada.
    """
    traj = _as_code_array(np.asarray(phase_trajectories), ndim=2)
    if traj.shape[0] < 1 or traj.shape[1] < 1:
        raise ValueError(f"se necesitan trayectorias no vacías, recibido shape {traj.shape}")
    biomes = tuple(cell_biomes)
    if not biomes:
        raise ValueError("cell_biomes no puede estar vacío")
    if members_per_trajectory < 1:
        raise ValueError(f"members_per_trajectory debe ser ≥ 1, recibido {members_per_trajectory}")
    for name, cv in (("common_noise_cv", common_noise_cv), ("cell_noise_cv", cell_noise_cv)):
        if not np.isfinite(cv) or cv < 0:
            raise ValueError(f"{name} debe ser finito y ≥ 0, recibido {cv}")

    n_traj, horizon = traj.shape
    n_cells = len(biomes)

    rng = np.random.default_rng(seed)
    member_trajectory = np.repeat(np.arange(n_traj), members_per_trajectory)
    member_phases = traj[member_trajectory]  # (miembros, meses) por miembro

    climatology = np.empty(n_cells)
    base = np.empty((member_trajectory.size, n_cells, horizon))
    factor_vectors: dict[str, np.ndarray] = {}
    for idx, biome in enumerate(biomes):
        if biome not in biome_climatology:
            raise ValueError(f"sin climatología para el bioma {biome!r}")
        clim = float(biome_climatology[biome])
        if not np.isfinite(clim) or clim < 0:
            raise ValueError(f"la climatología de {biome!r} debe ser finita y ≥ 0, recibido {clim}")
        climatology[idx] = clim
        factor_vectors.setdefault(biome, _factor_vector(biome_factors, biome))
        base[:, idx, :] = clim * factor_vectors[biome][member_phases]

    common_noise = _lognormal_mean1(rng, float(common_noise_cv), (member_trajectory.size, 1, horizon))
    cell_noise = _lognormal_mean1(rng, float(cell_noise_cv), base.shape)
    precipitation = base * common_noise * cell_noise

    return EnsemblePrecipitation(
        precipitation=precipitation,
        cell_biomes=biomes,
        member_trajectory=member_trajectory,
        phase_trajectories=traj,
    )


# ---------------------------------------------------------------------------
# Evaluación de skill por horizonte frente a climatología
# ---------------------------------------------------------------------------


def empirical_crps(members: np.ndarray, observations: np.ndarray) -> np.ndarray:
    """CRPS empírico de un ensemble: ``E|X−y| − ½·E|X−X'|``.

    ``members`` tiene forma (M, ...), ``observations`` forma (...) — el
    resultado es (...) promediando el primer término sobre los M miembros
    y calculando el segundo por la fórmula ordenada
    ``E|X−X'| = (2/M²)·Σ_i (2i−1−M)·x_(i)`` (x ordenados ascendentemente).
    """
    ens = np.asarray(members, dtype=float)
    obs = np.asarray(observations, dtype=float)
    if ens.ndim < 1 or ens.shape[0] < 1:
        raise ValueError(f"members debe tener eje de miembros, recibido shape {ens.shape}")
    if obs.shape != ens.shape[1:]:
        raise ValueError(f"observations debe tener shape {ens.shape[1:]}, recibido {obs.shape}")
    m = ens.shape[0]
    mae_term = np.mean(np.abs(ens - obs), axis=0)
    if m == 1:
        return mae_term
    ordered = np.sort(ens, axis=0)
    weights = (2.0 * np.arange(1, m + 1) - 1.0 - m).reshape((m,) + (1,) * (ens.ndim - 1))
    pair_term = (2.0 / (m * m)) * np.sum(ordered * weights, axis=0)
    crps: np.ndarray = mae_term - 0.5 * pair_term
    return crps


@dataclass(frozen=True)
class HorizonSkill:
    """Skill de una ventana de horizontes frente a climatología.

    ``skill = 1 − score_ensemble/score_climatología`` (>0 mejor que
    climatología, 0 igual, <0 peor). Si el score de climatología es 0 el
    skill no es definible y se reporta 0.0 por convención.
    """

    label: str
    start_month: int  # primer mes de la ventana (1-based, inclusivo)
    end_month: int  # último mes de la ventana (1-based, inclusivo)
    mae_ensemble_median: float
    mae_climatology: float
    skill_mae: float
    crps_ensemble: float
    crps_climatology: float
    skill_crps: float


def _skill(score: float, baseline: float) -> float:
    return 0.0 if baseline == 0.0 else 1.0 - score / baseline


def evaluate_by_horizon(
    precipitation: np.ndarray,
    observations: np.ndarray,
    climatology: np.ndarray | float,
    *,
    windows: Sequence[tuple[str, int, int]] = DEFAULT_HORIZON_WINDOWS,
) -> dict[str, HorizonSkill]:
    """Skill por ventana de horizonte (MAE de la mediana y CRPS empírico).

    ``precipitation``: (miembros, celdas, meses) o (miembros, meses);
    ``observations``: (celdas, meses) o (meses,); ``climatology``: valor
    por celda (celdas,) o escalar (forecast puntual determinista, cuyo
    CRPS coincide con su MAE). El ensemble se resume por su mediana por
    celda/mes para el MAE.
    """
    ens = np.asarray(precipitation, dtype=float)
    obs = np.asarray(observations, dtype=float)
    if ens.ndim == 2:
        ens = ens[:, None, :]
        obs = obs[None, :] if obs.ndim == 1 else obs
    if ens.ndim != 3:
        raise ValueError(f"precipitation debe ser 2D o 3D, recibido shape {ens.shape}")
    n_cells, horizon = ens.shape[1], ens.shape[2]
    if obs.shape != (n_cells, horizon):
        raise ValueError(f"observations debe tener shape {(n_cells, horizon)}, recibido {obs.shape}")
    clim = np.asarray(climatology, dtype=float)
    if clim.ndim == 0:
        clim = np.full(n_cells, float(clim))
    if clim.shape != (n_cells,):
        raise ValueError(f"climatology debe ser escalar o de longitud {n_cells}, recibido shape {clim.shape}")
    if not windows:
        raise ValueError("windows no puede estar vacío")

    median = np.median(ens, axis=0)  # (celdas, meses)
    results: dict[str, HorizonSkill] = {}
    for label, start, end in windows:
        if not (1 <= start <= end <= horizon):
            raise ValueError(f"ventana {label!r} fuera de rango: ({start}, {end}) con horizonte {horizon}")
        block_ens = ens[:, :, start - 1 : end]
        block_obs = obs[:, start - 1 : end]
        mae_ens = float(np.mean(np.abs(median[:, start - 1 : end] - block_obs)))
        mae_clim = float(np.mean(np.abs(clim[:, None] - block_obs)))
        crps_ens = float(np.mean(empirical_crps(block_ens, block_obs)))
        results[label] = HorizonSkill(
            label=label,
            start_month=int(start),
            end_month=int(end),
            mae_ensemble_median=mae_ens,
            mae_climatology=mae_clim,
            skill_mae=_skill(mae_ens, mae_clim),
            crps_ensemble=crps_ens,
            crps_climatology=mae_clim,  # forecast puntual: CRPS = MAE
            skill_crps=_skill(crps_ens, mae_clim),
        )
    return results


# ---------------------------------------------------------------------------
# Demo sintética
# ---------------------------------------------------------------------------


def _synthetic_oni_history(n_months: int = 420, seed: int = 7) -> np.ndarray:
    """Serie ONI inventada: fases Markov persistentes + ruido por fase."""
    true_matrix = validate_transition_matrix(
        np.array([[0.88, 0.10, 0.02], [0.06, 0.88, 0.06], [0.02, 0.10, 0.88]]),
    )
    phases = generate_phase_trajectories(EnsoPhase.NEUTRAL, true_matrix, n_trajectories=1, horizon_months=n_months, seed=seed)[0]
    centres = np.array([-1.2, 0.0, 1.3])
    rng = np.random.default_rng(seed + 1)
    oni: np.ndarray = centres[phases] + rng.normal(0.0, 0.35, n_months)
    oni = np.clip(oni, -2.5, 2.5)
    # Neutral «de verdad» no debe cruzar los umbrales sólo por ruido de demo:
    neutral = phases == int(EnsoPhase.NEUTRAL)
    oni[neutral] = np.clip(oni[neutral], -0.49, 0.49)
    return oni


def _mean_pairwise_correlation(
    precipitation: np.ndarray,
    member_trajectory: np.ndarray,
) -> tuple[float, float]:
    """Corr. media intra-miembro vs inter-miembro (trayectorias distintas)."""
    within: list[float] = []
    between: list[float] = []
    n_members = precipitation.shape[0]
    for m in range(n_members):
        a, b = precipitation[m, 0], precipitation[m, 1]
        if np.std(a) > 0 and np.std(b) > 0:
            within.append(float(np.corrcoef(a, b)[0, 1]))
        partner = next((j for j in range(n_members) if member_trajectory[j] != member_trajectory[m]), None)
        if partner is not None:
            c = precipitation[partner, 1]
            if np.std(a) > 0 and np.std(c) > 0:
                between.append(float(np.corrcoef(a, c)[0, 1]))
    return float(np.mean(within)), float(np.mean(between))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m mal_data_climate.ml.enso_scenarios",
        description="Escenarios ENSO a 24 meses con incertidumbre de fase (demo sintética).",
    )
    parser.add_argument("--demo", action="store_true", help="ejecuta con datos sintéticos etiquetados")
    args = parser.parse_args(argv)
    if not args.demo:
        print("uso: --demo para la demo sintética")
        return 0

    print("DEMO SINTETICA — datos inventados, NO es una prediccion real")
    oni = _synthetic_oni_history()
    phases = classify_enso_phases(oni)
    matrix = estimate_transition_matrix(phases, alpha=1.0)
    current = EnsoPhase.from_code(int(phases[-1]))
    print(f"\nSerie ONI sintetica: {oni.size} meses; fase actual (ultimo mes): {current.label}")
    print("Matriz de transicion estimada (filas: desde La Nina / Neutral / El Nino):")
    print(np.round(matrix, 3))

    trajectories = generate_phase_trajectories(current, matrix, n_trajectories=400, horizon_months=24, seed=123)
    print("\nProbabilidades de escenario a 24 meses (trayectorias dominadas por fase):")
    for phase, prob in sorted(scenario_probabilities(trajectories).items(), key=lambda kv: -kv[1]):
        print(f"  {phase.label:10s} {prob:.3f}")

    cell_biomes = ("savanna", "savanna", "semi_arid", "rainforest")
    climatology_by_biome = {"savanna": 120.0, "semi_arid": 45.0, "rainforest": 210.0}
    ensemble = propagate_precipitation(
        trajectories,
        cell_biomes,
        climatology_by_biome,
        DEFAULT_BIOME_FACTORS,
        members_per_trajectory=2,
        seed=456,
    )
    print(f"\nEnsemble: {ensemble.n_members} miembros x {ensemble.n_cells} celdas x {ensemble.horizon_months} meses")
    within, between = _mean_pairwise_correlation(ensemble.precipitation, ensemble.member_trajectory)
    print(f"Coherencia espacial: corr. intra-miembro {within:.3f} > inter-miembro (tray. distinta) {between:.3f}")

    # «Verdad» sintetica: una trayectoria retenida, mismo modelo de propagacion.
    truth_traj = generate_phase_trajectories(current, matrix, n_trajectories=1, horizon_months=24, seed=999)
    truth = propagate_precipitation(
        truth_traj,
        cell_biomes,
        climatology_by_biome,
        DEFAULT_BIOME_FACTORS,
        members_per_trajectory=1,
        common_noise_cv=0.15,
        seed=789,
    ).precipitation[0]
    clim_per_cell = np.array([climatology_by_biome[b] for b in cell_biomes])
    skills = evaluate_by_horizon(ensemble.precipitation, truth, clim_per_cell)
    print("\nSkill vs climatologia por horizonte (sintetico; se espera que decaiga):")
    print(f"{'ventana':>8s} {'MAE_ens':>9s} {'MAE_clim':>9s} {'skill_MAE':>10s} {'skill_CRPS':>11s}")
    for skill in skills.values():
        print(f"{skill.label:>8s} {skill.mae_ensemble_median:9.2f} {skill.mae_climatology:9.2f} {skill.skill_mae:10.3f} {skill.skill_crps:11.3f}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
