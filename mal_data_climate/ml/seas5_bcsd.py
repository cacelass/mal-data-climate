"""Fusión SEAS5-BCSD (dinámico, leads 0-6) + Markov×ENSO ENS-001 (leads 7-24).

CLIMATE-015. Base bibliográfica y decisión (ver ``docs/references/19-seas5-bcsd.md``):

- Weber et al. 2026, ESSD 18:5259 (DOI 10.5194/essd-18-5259-2026); datos en
  WDCC, DOI 10.26050/WDCC/SEAS5-BCSD: SEAS5 corregido de sesgo y bajado de
  escala (*bias-corrected and spatial disaggregation*, BCSD) a 0.25°,
  mensual, 1981-2024, 25 miembros en hindcast / 51 en operativo, leads ≤ 7 m.
  El SEAS5 crudo tiene CRPSS negativo en África; el BCSD supera a la
  climatología en LM0 y es positivo en el 69,7 % de las celdas en LM1-3.
- Atiah 2025: SEAS5.1 supera a CFSv2.

Este módulo **no reimplementa** la corrección BCSD (la hace el producto
WDCC; ver doc 19). Consume sus arrays tal cual — ``(miembros, leads, celdas)``
con leads 0..6 — sin cambiar la interfaz cuando lleguen datos reales.

Acceso al dataset (verificado 2026-12-15, sin credenciales): la landing del
WDCC responde 200 vía DOI, pero declara ``"downloadInfo":null`` y
``"permission":"Please login to check permission and download options"``;
no hay descarga anónima de una variable/mes/región. ``probe_wdcc_access``
reproduce esa comprobación de forma acotada (solo manual, nunca en tests ni
en ``--demo``). Hasta tener acceso, todo lo que se ejecuta usa una fixture
sintética **etiquetada** que imita la estructura BCSD
(miembros × lead × celda) y **no demuestra skill real**.

Fusión (gate por bioma×lead, en código):

- Leads 0-6: ensemble dinámico BCSD; en 1-6 se mezcla con el componente
  Markov×ENSO (ENS-001, ``ml/enso_scenarios.py``) con peso ``λ`` por bioma
  estimado out-of-sample en una grid simple (0,0 de 0,1, como CLIMATE-007).
  El lead 0 no tiene contrapartida Markov (ENS-001 empieza en el mes 1),
  así que ahí el dinámico va puro.
- Leads 7-24: Markov×ENSO (ENS-001) en solitario.
- Si el CRPSS OOS del producto fusionado para ese (bioma, lead) es ≤ 0
  (o no hay estimación), ese bioma×lead **degrada a climatología**:
  ensemble constante igual a la climatología de la celda. Sin evidencia de
  skill no se emite pronóstico, se emite climatología.

**Activación (activation), la segunda variable.** Además del CRPSS de
precipitación, el backlog de CLIMATE-015 exige el CRPSS de **activación**:
un mes (celda, lead) está «activado» si su precipitación mensual supera un
umbral definido por bioma (``DEFAULT_ACTIVATION_THRESHOLDS_MM``); la
probabilidad de activación del ensemble es la fracción de miembros que
superan el umbral. El CRPSS de activación es el skill Bernoulli/Brier
frente a la climatología de activación (frecuencia observada en el pool de
hindcasts), con el mismo gate por bioma×lead: si CRPSS ≤ 0, la probabilidad
de activación degrada a la climatológica de activación. Ver doc 19.

    python -m mal_data_climate.ml.seas5_bcsd --demo          # sintético, etiquetado
    python -m mal_data_climate.ml.seas5_bcsd --probe-wdcc    # manual, red acotada
"""

from __future__ import annotations

import argparse
import math
import urllib.error
import urllib.request
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np

from mal_data_climate.ml.enso_scenarios import (
    DEFAULT_BIOME_FACTORS,
    EnsoPhase,
    empirical_crps,
    generate_phase_trajectories,
    propagate_precipitation,
)

#: Lead máximo del componente dinámico BCSD (leads 0..6, ≤ 7 meses).
DYNAMIC_MAX_LEAD = 6
#: Meses del componente Markov×ENSO (ENS-001): leads 1..24.
MARKOV_HORIZON_MONTHS = 24
#: Lead máximo del producto fusionado.
FUSED_MAX_LEAD = 24
#: Grid de λ (peso del dinámico BCSD) para la estimación OOS, como CLIMATE-007.
DEFAULT_LAMBDA_GRID: tuple[float, ...] = tuple(i / 10.0 for i in range(11))

#: DOI del dataset SEAS5-BCSD (WDCC) y landing pública (requiere login).
WDCC_DOI = "10.26050/WDCC/SEAS5-BCSD"
WDCC_LANDING_URL = "https://www.wdc-climate.de/ui/entry?acronym=SEAS5-BCSD"

#: Climatologías mensuales por bioma de la fixture/demo (mm/mes, ilustrativas).
SYNTHETIC_BIOME_CLIMATOLOGY: dict[str, float] = {"savanna": 120.0, "semi_arid": 45.0, "rainforest": 210.0}
#: Dispersión lognormal del miembro BCSD sintético por lead: σ = base + slope·lead.
_SYNTHETIC_BCSD_SIGMA_BASE = 0.18
_SYNTHETIC_BCSD_SIGMA_SLOPE: dict[str, float] = {"savanna": 0.07, "semi_arid": 0.19, "rainforest": 0.05}
#: Sesgo logarítmico del componente Markov sintético por lead (degradación a plazo).
_SYNTHETIC_MARKOV_LOG_BIAS_PER_LEAD = 0.025

#: Umbrales de ACTIVACIÓN (activation) por bioma, en mm/mes: un mes/celda está
#: activado si su precipitación mensual es ≥ umbral de su bioma. Valores
#: ilustrativos (orden de magnitud de un mes húmedo por bioma); con datos
#: reales deben recalibrarse (p. ej. un cuantil de la climatología observada)
#: antes de cualquier uso operativo. La definición es UNA y única en todo el
#: módulo: superación del umbral mensual por celda.
DEFAULT_ACTIVATION_THRESHOLDS_MM: dict[str, float] = {"savanna": 100.0, "semi_arid": 50.0, "rainforest": 200.0}


# ---------------------------------------------------------------------------
# Validación de arrays BCSD / Markov / observaciones
# ---------------------------------------------------------------------------


def _as_finite_array(values: np.ndarray, name: str) -> np.ndarray:
    arr = np.asarray(values, dtype=float)
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contiene valores no finitos (enmascara los NaN/relleno antes de llamar)")
    return arr


def _validate_cell_biomes(cell_biomes: Sequence[str], n_cells: int) -> tuple[str, ...]:
    biomes = tuple(str(b) for b in cell_biomes)
    if len(biomes) != n_cells:
        raise ValueError(f"cell_biomes debe tener longitud {n_cells}, recibido {len(biomes)} ({biomes})")
    if not biomes:
        raise ValueError("cell_biomes no puede estar vacío")
    return biomes


def _biome_columns(cell_biomes: tuple[str, ...]) -> dict[str, np.ndarray]:
    """Índices de celda por bioma, en orden de primera aparición."""
    columns: dict[str, list[int]] = {}
    for idx, biome in enumerate(cell_biomes):
        columns.setdefault(biome, []).append(idx)
    return {biome: np.array(cols, dtype=np.int64) for biome, cols in columns.items()}


def _validate_bcsd_members(members: np.ndarray) -> np.ndarray:
    """Valida un ensemble BCSD ``(miembros, leads 0..L-1, celdas)``, L ≤ 7."""
    arr = _as_finite_array(members, "BCSD")
    if arr.ndim != 3:
        raise ValueError(f"BCSD debe ser 3D (miembros, leads, celdas), recibido shape {arr.shape}")
    n_members, n_leads, n_cells = arr.shape
    if n_members < 1 or n_cells < 1:
        raise ValueError(f"BCSD necesita ≥1 miembro y ≥1 celda, recibido shape {arr.shape}")
    if not 1 <= n_leads <= DYNAMIC_MAX_LEAD + 1:
        raise ValueError(f"BCSD debe tener leads 0..{DYNAMIC_MAX_LEAD} (≤7 leads), recibido {n_leads} leads")
    return arr


def _validate_markov_members(members: np.ndarray) -> np.ndarray:
    """Valida un ensemble Markov×ENSO ``(miembros, 24 meses, celdas)`` (leads 1..24)."""
    arr = _as_finite_array(members, "Markov×ENSO")
    if arr.ndim != 3:
        raise ValueError(f"Markov×ENSO debe ser 3D (miembros, meses 1..24, celdas), recibido shape {arr.shape}")
    if arr.shape[0] < 1 or arr.shape[2] < 1:
        raise ValueError(f"Markov×ENSO necesita ≥1 miembro y ≥1 celda, recibido shape {arr.shape}")
    if arr.shape[1] != MARKOV_HORIZON_MONTHS:
        raise ValueError(f"Markov×ENSO debe tener {MARKOV_HORIZON_MONTHS} meses (leads 1..24), recibido {arr.shape[1]}")
    return arr


def _validate_cases(cases: np.ndarray, name: str) -> np.ndarray:
    """Valida hindcasts ``(casos, miembros, leads, celdas)`` finitos."""
    arr = _as_finite_array(cases, name)
    if arr.ndim != 4:
        raise ValueError(f"{name} debe ser 4D (casos, miembros, leads, celdas), recibido shape {arr.shape}")
    if arr.shape[0] < 1 or arr.shape[1] < 1 or arr.shape[3] < 1:
        raise ValueError(f"{name} necesita ≥1 caso, ≥1 miembro y ≥1 celda, recibido shape {arr.shape}")
    return arr


def _validate_climatology(climatology_per_cell: np.ndarray, n_cells: int) -> np.ndarray:
    clim = _as_finite_array(climatology_per_cell, "climatología")
    if clim.shape != (n_cells,):
        raise ValueError(f"climatología debe tener shape ({n_cells},), recibido {clim.shape}")
    return clim


# ---------------------------------------------------------------------------
# CRPSS por bioma×lead y estimación de λ por bioma (OOS, grid simple)
# ---------------------------------------------------------------------------


def crpss(ensemble_members: np.ndarray, observations: np.ndarray, climatology: np.ndarray | float) -> float:
    """CRPSS de un ensemble frente a climatología: ``1 − CRPS_ens/CRPS_clim``.

    ``ensemble_members``: ``(miembros, ...)``; ``observations``: ``(...)``;
    ``climatology``: escalar o array broadcastable a ``observations`` (el
    forecast climatológico es puntual, así que su CRPS es su MAE). Si el
    CRPS de climatología es 0, el skill no es definible y se devuelve 0.0.
    """
    ens = _as_finite_array(ensemble_members, "ensemble")
    obs = np.asarray(observations, dtype=float)
    if ens.ndim < 1 or ens.shape[0] < 1:
        raise ValueError(f"ensemble debe tener eje de miembros, recibido shape {ens.shape}")
    if obs.shape != ens.shape[1:]:
        raise ValueError(f"observations debe tener shape {ens.shape[1:]}, recibido {obs.shape}")
    clim = np.asarray(climatology, dtype=float)
    if clim.shape != obs.shape:
        clim = np.broadcast_to(clim, obs.shape)
    crps_ens = float(np.mean(empirical_crps(ens, obs)))
    crps_clim = float(np.mean(np.abs(obs - clim)))
    if crps_clim == 0.0 or not math.isfinite(crps_clim):
        return 0.0
    return 1.0 - crps_ens / crps_clim


def crpss_by_biome_lead(
    cases: np.ndarray,
    observations: np.ndarray,
    climatology_per_cell: np.ndarray,
    cell_biomes: Sequence[str],
    *,
    first_lead: int = 0,
) -> dict[str, dict[int, float]]:
    """CRPSS por bioma y lead de unos hindcasts ensemble.

    ``cases``: ``(casos, miembros, leads, celdas)``; ``observations``:
    ``(casos, leads, celdas)`` con el mismo eje de leads; ``first_lead`` es
    el lead del índice 0 (0 para BCSD, 1 para Markov×ENSO). Devuelve
    ``{bioma: {lead: crpss}}`` promediando CRPS/MAE sobre casos y celdas
    del bioma.
    """
    ens_cases = _validate_cases(cases, "hindcasts")
    n_cases, _, n_leads, n_cells = ens_cases.shape
    biomes = _validate_cell_biomes(cell_biomes, n_cells)
    clim = _validate_climatology(climatology_per_cell, n_cells)
    obs = _as_finite_array(observations, "observations")
    if obs.shape != (n_cases, n_leads, n_cells):
        raise ValueError(f"observations debe tener shape {(n_cases, n_leads, n_cells)}, recibido {obs.shape}")

    result: dict[str, dict[int, float]] = {}
    for biome, cols in _biome_columns(biomes).items():
        clim_biome = np.tile(clim[cols], n_cases)
        table: dict[int, float] = {}
        for pos in range(n_leads):
            ens = ens_cases[:, :, pos][:, :, cols].transpose(1, 0, 2).reshape(ens_cases.shape[1], -1)
            obs_flat = obs[:, pos][:, cols].reshape(-1)
            table[first_lead + pos] = crpss(ens, obs_flat, clim_biome)
        result[biome] = table
    return result


def _validate_lambda_grid(grid: Sequence[float] | None) -> tuple[float, ...]:
    values = DEFAULT_LAMBDA_GRID if grid is None else tuple(float(g) for g in grid)
    if not values:
        raise ValueError("la grid de λ no puede estar vacía")
    for value in values:
        if not math.isfinite(value) or not 0.0 <= value <= 1.0:
            raise ValueError(f"λ debe ser finito y estar en [0, 1], recibido {value}")
    return values


def estimate_lambda_by_biome(
    bcsd_cases: np.ndarray,
    markov_cases: np.ndarray,
    observations: np.ndarray,
    cell_biomes: Sequence[str],
    *,
    markov_first_lead: int = 1,
    grid: Sequence[float] | None = None,
) -> dict[str, float]:
    """Estima λ por bioma (peso del dinámico BCSD) minimizando el CRPS OOS.

    Grid simple sobre los leads en solape entre ambos componentes (para
    BCSD leads 0..6 y Markov desde el lead 1: solape 1..6), promediando el
    CRPS sobre casos y celdas del bioma; en empate gana el λ menor (como en
    CLIMATE-007). ``observations`` va alineado con ``bcsd_cases``:
    ``(casos, leads BCSD, celdas)``. El miembro fusionado ``m`` empareja el
    miembro BCSD ``m`` con el Markov ``m mod M_markov`` (emparejamiento
    determinista, sin remuestreo).
    """
    bcsd = _validate_cases(bcsd_cases, "hindcasts BCSD")
    n_cases, n_members, n_leads_bcsd, n_cells = bcsd.shape
    if n_leads_bcsd > DYNAMIC_MAX_LEAD + 1:
        raise ValueError(f"BCSD debe tener leads 0..{DYNAMIC_MAX_LEAD}, recibido {n_leads_bcsd} leads")
    markov = _validate_cases(markov_cases, "hindcasts Markov×ENSO")
    if markov.shape[0] != n_cases or markov.shape[3] != n_cells:
        raise ValueError(f"Markov debe compartir casos ({n_cases}) y celdas ({n_cells}), recibido shape {markov.shape}")
    biomes = _validate_cell_biomes(cell_biomes, n_cells)
    obs = _as_finite_array(observations, "observations")
    if obs.shape != (n_cases, n_leads_bcsd, n_cells):
        raise ValueError(f"observations debe tener shape {(n_cases, n_leads_bcsd, n_cells)}, recibido {obs.shape}")
    lambdas_grid = _validate_lambda_grid(grid)

    n_markov_members, n_leads_markov = markov.shape[1], markov.shape[2]
    overlap_bcsd = [lead for lead in range(n_leads_bcsd) if markov_first_lead <= lead < markov_first_lead + n_leads_markov]
    if not overlap_bcsd:
        raise ValueError("sin leads en solape entre BCSD y Markov×ENSO: no se puede estimar λ")
    overlap_markov_pos = [lead - markov_first_lead for lead in overlap_bcsd]
    member_idx = np.arange(n_members) % n_markov_members

    result: dict[str, float] = {}
    for biome, cols in _biome_columns(biomes).items():
        bcsd_sel = bcsd[:, :, overlap_bcsd][:, :, :, cols]  # (casos, miembros, solape, celdas bioma)
        markov_sel = markov[:, :, overlap_markov_pos][:, :, :, cols][:, member_idx]  # emparejado por miembro
        obs_flat = obs[:, overlap_bcsd][:, :, cols].reshape(-1)
        best_lambda, best_crps = lambdas_grid[0], math.inf
        for lam in lambdas_grid:
            fused = lam * bcsd_sel + (1.0 - lam) * markov_sel
            ens = fused.transpose(1, 0, 2, 3).reshape(n_members, -1)
            crps_value = float(np.mean(empirical_crps(ens, obs_flat)))
            if crps_value < best_crps:  # estricto: en empate gana el primer λ (el menor)
                best_crps, best_lambda = crps_value, lam
        result[biome] = float(best_lambda)
    return result


# ---------------------------------------------------------------------------
# Gate de skill por bioma×lead
# ---------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class BiomeLeadGate:
    """Gate CRPSS por bioma×lead: solo se pronostica donde hay skill OOS > 0.

    ``crpss_by_biome[bioma][lead]`` es el CRPSS OOS del producto fusionado.
    Un bioma/lead ausente, ≤ 0 o no finito **no** pasa el gate (degrada a
    climatología): sin evidencia de skill no se emite pronóstico dinámico.
    """

    crpss_by_biome: Mapping[str, Mapping[int, float]]

    def crpss(self, biome: str, lead: int) -> float:
        """CRPSS estimado para (bioma, lead); 0.0 si no hay estimación."""
        table = self.crpss_by_biome.get(biome)
        if table is None:
            return 0.0
        return float(table.get(int(lead), 0.0))

    def allows(self, biome: str, lead: int) -> bool:
        """True solo si CRPSS(bioma, lead) es finito y > 0."""
        value = self.crpss(biome, lead)
        return math.isfinite(value) and value > 0.0

    @classmethod
    def from_arrays(cls, table: Mapping[str, Sequence[float]], *, first_lead: int = 0) -> BiomeLeadGate:
        """Construye el gate desde arrays por bioma indexados por posición de lead."""
        return cls({biome: {first_lead + pos: float(v) for pos, v in enumerate(values)} for biome, values in table.items()})


# ---------------------------------------------------------------------------
# ACTIVACIÓN (activation): CRPSS Bernoulli/Brier por bioma×lead
# ---------------------------------------------------------------------------
#
# Definición única (ver doc 19): un mes/celda está ACTIVADO si su
# precipitación mensual >= umbral del bioma. La probabilidad de activación
# de un ensemble es la fracción de miembros sobre el umbral; la activación
# observada es el indicador 0/1 de la observación. El CRPSS de activación es
# el Brier skill score frente a la climatología de activación (para un
# evento Bernoulli, el CRPS se reduce al Brier score (p-o)^2), con el mismo
# gate BiomeLeadGate: CRPSS <= 0 degrada la probabilidad a la climatológica.


def _validate_activation_thresholds(thresholds_by_biome: Mapping[str, float], biomes: tuple[str, ...]) -> np.ndarray:
    """Umbral de activación (mm/mes) por celda, desde la tabla por bioma."""
    thresholds = np.empty(len(biomes), dtype=float)
    for idx, biome in enumerate(biomes):
        if biome not in thresholds_by_biome:
            raise ValueError(f"sin umbral de activación para el bioma {biome!r}")
        value = float(thresholds_by_biome[biome])
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"umbral de activación[{biome!r}] debe ser finito y ≥ 0, recibido {value}")
        thresholds[idx] = value
    return thresholds


def _validate_ensemble_3d(members: np.ndarray, name: str) -> np.ndarray:
    arr = _as_finite_array(members, name)
    if arr.ndim != 3:
        raise ValueError(f"{name} debe ser 3D (miembros, leads, celdas), recibido shape {arr.shape}")
    if arr.shape[0] < 1 or arr.shape[1] < 1 or arr.shape[2] < 1:
        raise ValueError(f"{name} necesita ≥1 miembro, ≥1 lead y ≥1 celda, recibido shape {arr.shape}")
    return arr


def activation_probability(
    members: np.ndarray,
    cell_biomes: Sequence[str],
    thresholds_by_biome: Mapping[str, float] = DEFAULT_ACTIVATION_THRESHOLDS_MM,
) -> np.ndarray:
    """Probabilidad de ACTIVACIÓN por (lead, celda): fracción de miembros ≥ umbral.

    ``members``: ``(miembros, leads, celdas)`` de precipitación (BCSD,
    fusionado o Markov; la definición no depende del componente). Devuelve
    ``(leads, celdas)`` con valores en [0, 1]. El umbral se aplica por celda
    según su bioma (comparación ≥, inclusiva).
    """
    arr = _validate_ensemble_3d(members, "ensemble de precipitación")
    biomes = _validate_cell_biomes(cell_biomes, arr.shape[2])
    thresholds = _validate_activation_thresholds(thresholds_by_biome, biomes)
    return np.asarray(np.mean(arr >= thresholds, axis=0), dtype=float)


def observed_activation(
    observations: np.ndarray,
    cell_biomes: Sequence[str],
    thresholds_by_biome: Mapping[str, float] = DEFAULT_ACTIVATION_THRESHOLDS_MM,
) -> np.ndarray:
    """Indicador de ACTIVACIÓN observada (bool) con la misma definición.

    ``observations``: ``(..., celdas)``; devuelve bool ``(...)`` con
    precipitación ≥ umbral del bioma de cada celda.
    """
    obs = _as_finite_array(observations, "observations")
    if obs.ndim < 1:
        raise ValueError(f"observations debe tener al menos el eje de celdas, recibido shape {obs.shape}")
    biomes = _validate_cell_biomes(cell_biomes, obs.shape[-1])
    thresholds = _validate_activation_thresholds(thresholds_by_biome, biomes)
    result: np.ndarray = np.asarray(obs >= thresholds)
    return result


def activation_crpss(
    probabilities: np.ndarray,
    observed: np.ndarray,
    climatology_probability: np.ndarray | float,
) -> float:
    """CRPSS de ACTIVACIÓN (Bernoulli/Brier skill) frente a climatología.

    ``1 − BS/BS_clim`` con BS = media de ``(p−o)²`` (Brier; para Bernoulli
    el CRPS coincide con el Brier). ``probabilities`` y ``observed`` (0/1)
    deben tener la misma shape; ``climatology_probability`` escalar o
    broadcastable, en [0, 1]. Si BS_clim = 0 el skill no es definible y se
    devuelve 0.0. > 0 mejor que climatología; ≤ 0 peor o igual (el gate
    degrada en ese caso).
    """
    probs = _as_finite_array(probabilities, "probabilidades de activación")
    if np.any((probs < 0.0) | (probs > 1.0)):
        raise ValueError("las probabilidades de activación deben estar en [0, 1]")
    obs_arr = np.asarray(observed)
    obs = obs_arr.astype(float) if obs_arr.dtype == bool else _as_finite_array(observed, "activación observada")
    if obs.shape != probs.shape:
        raise ValueError(f"observed debe tener shape {probs.shape}, recibido {obs.shape}")
    if not np.all((obs == 0.0) | (obs == 1.0)):
        raise ValueError("la activación observada debe ser 0/1 (o bool)")
    clim = np.asarray(climatology_probability, dtype=float)
    if clim.shape != probs.shape:
        clim = np.broadcast_to(clim, probs.shape)
    if not np.all(np.isfinite(clim)) or np.any((clim < 0.0) | (clim > 1.0)):
        raise ValueError("la climatología de activación debe ser finita y estar en [0, 1]")
    brier = float(np.mean((probs - obs) ** 2))
    brier_clim = float(np.mean((clim - obs) ** 2))
    if brier_clim == 0.0 or not math.isfinite(brier_clim):
        return 0.0
    return 1.0 - brier / brier_clim


def activation_climatology_by_biome_lead(
    observations: np.ndarray,
    cell_biomes: Sequence[str],
    thresholds_by_biome: Mapping[str, float] = DEFAULT_ACTIVATION_THRESHOLDS_MM,
    *,
    first_lead: int = 0,
) -> dict[str, dict[int, float]]:
    """Climatología de ACTIVACIÓN por bioma×lead: frecuencia observada.

    Es la probabilidad de referencia del CRPSS de activación: fracción de
    casos×celdas del bioma activados en cada lead del pool de observaciones
    del hindcast (la climatología hindcast estándar; con pocos casos es una
    estimación ruidosa, ver limitaciones en doc 19).
    """
    obs = _as_finite_array(observations, "observations")
    if obs.ndim != 3:
        raise ValueError(f"observations debe ser 3D (casos, leads, celdas), recibido shape {obs.shape}")
    biomes = _validate_cell_biomes(cell_biomes, obs.shape[2])
    act = observed_activation(obs, biomes, thresholds_by_biome)
    result: dict[str, dict[int, float]] = {}
    for biome, cols in _biome_columns(biomes).items():
        result[biome] = {first_lead + pos: float(np.mean(act[:, pos][:, cols])) for pos in range(obs.shape[1])}
    return result


def activation_crpss_by_biome_lead(
    cases: np.ndarray,
    observations: np.ndarray,
    cell_biomes: Sequence[str],
    thresholds_by_biome: Mapping[str, float] = DEFAULT_ACTIVATION_THRESHOLDS_MM,
    *,
    first_lead: int = 0,
) -> dict[str, dict[int, float]]:
    """CRPSS de ACTIVACIÓN por bioma×lead de unos hindcasts de precipitación.

    ``cases``: ``(casos, miembros, leads, celdas)``; ``observations``:
    ``(casos, leads, celdas)``. La probabilidad de activación de cada
    caso/lead/celda es la fracción de miembros ≥ umbral del bioma; la
    referencia es la climatología de activación del propio pool de
    observaciones (``activation_climatology_by_biome_lead``).
    """
    ens_cases = _validate_cases(cases, "hindcasts")
    n_cases, _, n_leads, n_cells = ens_cases.shape
    biomes = _validate_cell_biomes(cell_biomes, n_cells)
    thresholds = _validate_activation_thresholds(thresholds_by_biome, biomes)
    obs = _as_finite_array(observations, "observations")
    if obs.shape != (n_cases, n_leads, n_cells):
        raise ValueError(f"observations debe tener shape {(n_cases, n_leads, n_cells)}, recibido {obs.shape}")

    probs = np.mean(ens_cases >= thresholds, axis=1)  # (casos, leads, celdas)
    obs_act = observed_activation(obs, biomes, thresholds_by_biome)
    clim_table = activation_climatology_by_biome_lead(obs, biomes, thresholds_by_biome, first_lead=first_lead)

    result: dict[str, dict[int, float]] = {}
    for biome, cols in _biome_columns(biomes).items():
        table: dict[int, float] = {}
        for pos in range(n_leads):
            lead = first_lead + pos
            table[lead] = activation_crpss(probs[:, pos][:, cols], obs_act[:, pos][:, cols], clim_table[biome][lead])
        result[biome] = table
    return result


@dataclass(frozen=True, eq=False)
class ActivationForecast:
    """Probabilidades de ACTIVACIÓN (activation) por (lead, celda) ya gateadas.

    ``probabilities``: ``(leads, celdas)`` alineado con ``leads``. Donde el
    gate no permite (bioma, lead), la probabilidad es la climatológica de
    activación y el lead consta en ``degraded_leads_by_biome``.
    """

    probabilities: np.ndarray
    leads: tuple[int, ...]
    cell_biomes: tuple[str, ...]
    thresholds_by_biome: dict[str, float]
    degraded_leads_by_biome: dict[str, tuple[int, ...]] = field(default_factory=dict)

    @property
    def n_leads(self) -> int:
        return int(self.probabilities.shape[0])

    def to_dict(self) -> dict[str, object]:
        return {
            "leads": list(self.leads),
            "thresholds_by_biome_mm": dict(self.thresholds_by_biome),
            "degraded_leads_by_biome": {b: list(leads_) for b, leads_ in self.degraded_leads_by_biome.items()},
        }


def activation_forecast(
    ensemble_members: np.ndarray,
    cell_biomes: Sequence[str],
    thresholds_by_biome: Mapping[str, float] = DEFAULT_ACTIVATION_THRESHOLDS_MM,
    *,
    gate: BiomeLeadGate | None = None,
    climatology_activation: Mapping[str, Mapping[int, float]] | None = None,
    first_lead: int = 0,
) -> ActivationForecast:
    """Probabilidad de activación de un ensemble, con el gate de activación.

    Sin ``gate`` devuelve la probabilidad cruda (fracción de miembros ≥
    umbral). Con ``gate`` (construido desde la tabla de CRPSS de activación),
    todo (bioma, lead) no permitido degrada a la probabilidad climatológica
    de activación indicada en ``climatology_activation`` (obligatoria en ese
    caso; si falta la climatología de un lead degradado se lanza ValueError
    — degradar a un número inventado sería peor que fallar).
    """
    arr = _validate_ensemble_3d(ensemble_members, "ensemble de precipitación")
    biomes = _validate_cell_biomes(cell_biomes, arr.shape[2])
    _validate_activation_thresholds(thresholds_by_biome, biomes)  # valida; activation_probability recomputa por celda
    probs = np.asarray(activation_probability(arr, biomes, thresholds_by_biome), dtype=float)
    leads = tuple(first_lead + pos for pos in range(arr.shape[1]))
    degraded: dict[str, set[int]] = {biome: set() for biome in _biome_columns(biomes)}

    if gate is not None:
        if climatology_activation is None:
            raise ValueError("con gate de activación se requiere climatology_activation (probabilidad climatológica por bioma×lead)")
        for cell_idx, biome in enumerate(biomes):
            for pos, lead in enumerate(leads):
                if not gate.allows(biome, lead):
                    clim_for_biome = climatology_activation.get(biome)
                    if clim_for_biome is None or lead not in clim_for_biome:
                        raise ValueError(f"sin climatología de activación para degradar ({biome!r}, lead {lead})")
                    clim_prob = float(clim_for_biome[lead])
                    if not math.isfinite(clim_prob) or not 0.0 <= clim_prob <= 1.0:
                        raise ValueError(f"climatología de activación[{biome!r}][{lead}] debe estar en [0, 1], recibido {clim_prob}")
                    probs[pos, cell_idx] = clim_prob
                    degraded[biome].add(lead)

    return ActivationForecast(
        probabilities=probs,
        leads=leads,
        cell_biomes=biomes,
        thresholds_by_biome={b: float(t) for b, t in thresholds_by_biome.items()},
        degraded_leads_by_biome={b: tuple(sorted(leads_)) for b, leads_ in degraded.items() if leads_},
    )


# ---------------------------------------------------------------------------
# Fusión BCSD (0-6) + Markov×ENSO (7-24) con λ por bioma y gate
# ---------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class FusedForecast:
    """Producto fusionado: ``ensemble`` (miembros, leads 0..24, celdas).

    El nº de miembros es el del BCSD entrante; los miembros Markov se
    emparejan por ``m mod M_markov``. ``degraded_leads_by_biome`` lista los
    leads que el gate degradó a climatología (ensemble constante) por bioma.
    """

    ensemble: np.ndarray
    cell_biomes: tuple[str, ...]
    lambdas_by_biome: dict[str, float]
    degraded_leads_by_biome: dict[str, tuple[int, ...]] = field(default_factory=dict)

    @property
    def n_members(self) -> int:
        return int(self.ensemble.shape[0])

    @property
    def leads(self) -> tuple[int, ...]:
        return tuple(range(FUSED_MAX_LEAD + 1))

    def to_dict(self) -> dict[str, object]:
        return {
            "n_members": self.n_members,
            "leads": list(self.leads),
            "lambdas_by_biome": dict(self.lambdas_by_biome),
            "degraded_leads_by_biome": {b: list(leads_) for b, leads_ in self.degraded_leads_by_biome.items()},
        }


def _fuse_single(
    bcsd_members: np.ndarray,
    markov_members: np.ndarray,
    cell_biomes: Sequence[str],
    climatology_per_cell: np.ndarray,
    lambdas_by_biome: Mapping[str, float],
    gate: BiomeLeadGate | None,
) -> FusedForecast:
    bcsd = _validate_bcsd_members(bcsd_members)
    markov = _validate_markov_members(markov_members)
    n_members, n_leads_bcsd, n_cells = bcsd.shape
    if markov.shape[2] != n_cells:
        raise ValueError(f"Markov y BCSD deben compartir celdas ({n_cells}), recibido Markov shape {markov.shape}")
    biomes = _validate_cell_biomes(cell_biomes, n_cells)
    clim = _validate_climatology(climatology_per_cell, n_cells)

    lambdas: dict[str, float] = {}
    for biome in _biome_columns(biomes):
        if biome not in lambdas_by_biome:
            raise ValueError(f"falta λ para el bioma {biome!r} en lambdas_by_biome")
        lam = float(lambdas_by_biome[biome])
        if not math.isfinite(lam) or not 0.0 <= lam <= 1.0:
            raise ValueError(f"λ[{biome!r}] debe ser finito y estar en [0, 1], recibido {lam}")
        lambdas[biome] = lam

    markov_matched = markov[np.arange(n_members) % markov.shape[0]]  # (miembros BCSD, 24, celdas)
    out = np.empty((n_members, FUSED_MAX_LEAD + 1, n_cells))
    degraded: dict[str, set[int]] = {biome: set() for biome in _biome_columns(biomes)}
    for cell_idx, biome in enumerate(biomes):
        lam = lambdas[biome]
        for lead in range(FUSED_MAX_LEAD + 1):
            if gate is not None and not gate.allows(biome, lead):
                out[:, lead, cell_idx] = clim[cell_idx]
                degraded[biome].add(lead)
            elif lead < n_leads_bcsd:
                dynamic = bcsd[:, lead, cell_idx]
                if lead >= 1:
                    out[:, lead, cell_idx] = lam * dynamic + (1.0 - lam) * markov_matched[:, lead - 1, cell_idx]
                else:  # lead 0: ENS-001 no tiene contrapartida en el mes 0
                    out[:, lead, cell_idx] = dynamic
            else:  # leads 7..24 (o huecos si el BCSD trae <7 leads): solo Markov×ENSO
                out[:, lead, cell_idx] = markov_matched[:, lead - 1, cell_idx]
    return FusedForecast(
        ensemble=out,
        cell_biomes=biomes,
        lambdas_by_biome=lambdas,
        degraded_leads_by_biome={b: tuple(sorted(leads_)) for b, leads_ in degraded.items() if leads_},
    )


def fuse_bcsd_markov(
    bcsd_members: np.ndarray,
    markov_members: np.ndarray,
    cell_biomes: Sequence[str],
    climatology_per_cell: np.ndarray,
    lambdas_by_biome: Mapping[str, float],
    gate: BiomeLeadGate,
) -> FusedForecast:
    """Fusiona un ensemble BCSD ``(miembros, leads 0..6, celdas)`` con Markov×ENSO.

    - Leads 0-6: dinámico BCSD (mezclado con Markov con peso λ del bioma en
      1-6; lead 0 puro BCSD). Leads 7-24: Markov×ENSO (ENS-001).
    - Gate: si ``gate`` no permite (bioma, lead) — CRPSS OOS ≤ 0, ausente o
      no finito — ese bioma×lead degenera a climatología y queda registrado
      en ``degraded_leads_by_biome``. La interfaz acepta los arrays BCSD
      reales (p. ej. 51 miembros operativos) sin cambios.
    """
    return _fuse_single(bcsd_members, markov_members, cell_biomes, climatology_per_cell, lambdas_by_biome, gate)


def fused_hindcast_crpss(
    bcsd_cases: np.ndarray,
    markov_cases: np.ndarray,
    observations_full: np.ndarray,
    climatology_per_cell: np.ndarray,
    cell_biomes: Sequence[str],
    *,
    markov_first_lead: int = 1,
    grid: Sequence[float] | None = None,
) -> tuple[dict[str, float], dict[str, dict[int, float]], np.ndarray]:
    """Estima λ y el CRPSS(lead 0..24, bioma) del producto fusionado, OOS.

    ``observations_full``: ``(casos, 25, celdas)`` con leads 0..24;
    ``markov_cases``: ``(casos, miembros, 24, celdas)`` con
    ``first_lead=1``. Devuelve ``(lambdas, tabla CRPSS del fusionado sin
    gate, casos fusionados)``. El CRPSS se calcula sobre el fusionado
    *sin* degradar — es la evidencia que alimenta el gate; degradar antes
    de medirlo contaminaría la medición.
    """
    bcsd = _validate_cases(bcsd_cases, "hindcasts BCSD")
    n_cases, _, n_leads_bcsd, n_cells = bcsd.shape
    if n_leads_bcsd > DYNAMIC_MAX_LEAD + 1:
        raise ValueError(f"BCSD debe tener leads 0..{DYNAMIC_MAX_LEAD}, recibido {n_leads_bcsd} leads")
    biomes = _validate_cell_biomes(cell_biomes, n_cells)
    clim = _validate_climatology(climatology_per_cell, n_cells)
    obs = _as_finite_array(observations_full, "observations_full")
    if obs.shape != (n_cases, FUSED_MAX_LEAD + 1, n_cells):
        raise ValueError(f"observations_full debe tener shape {(n_cases, FUSED_MAX_LEAD + 1, n_cells)}, recibido {obs.shape}")
    markov = _validate_cases(markov_cases, "hindcasts Markov×ENSO")
    if markov.shape[0] != n_cases or markov.shape[3] != n_cells or markov_first_lead + markov.shape[2] - 1 > FUSED_MAX_LEAD:
        raise ValueError(f"Markov incompatible (casos/celdas/leads 1..24), recibido shape {markov.shape}")

    lambdas = estimate_lambda_by_biome(bcsd, markov, obs[:, :n_leads_bcsd], biomes, markov_first_lead=markov_first_lead, grid=grid)
    fused_cases = np.stack([_fuse_single(bcsd[i], markov[i], biomes, clim, lambdas, gate=None).ensemble for i in range(n_cases)])
    table = crpss_by_biome_lead(fused_cases, obs, clim, biomes, first_lead=0)
    return lambdas, table, fused_cases


def fused_activation_crpss(
    bcsd_cases: np.ndarray,
    markov_cases: np.ndarray,
    observations_full: np.ndarray,
    climatology_per_cell: np.ndarray,
    cell_biomes: Sequence[str],
    thresholds_by_biome: Mapping[str, float] = DEFAULT_ACTIVATION_THRESHOLDS_MM,
    *,
    markov_first_lead: int = 1,
    grid: Sequence[float] | None = None,
) -> tuple[dict[str, float], dict[str, dict[int, float]], dict[str, dict[int, float]], np.ndarray]:
    """λ + CRPSS de ACTIVACIÓN (leads 0..24, bioma) del fusionado, OOS.

    Igual que ``fused_hindcast_crpss`` pero para la variable activación: la
    probabilidad de activación de cada caso fusionado es la fracción de
    miembros ≥ umbral del bioma, y la referencia es la climatología de
    activación del pool de observaciones. Devuelve ``(lambdas, tabla CRPSS
    de activación, climatología de activación, casos fusionados)``; la
    tabla alimenta directamente un ``BiomeLeadGate`` de activación para
    ``activation_forecast``.
    """
    lambdas, _precip_table, fused_cases = fused_hindcast_crpss(
        bcsd_cases,
        markov_cases,
        observations_full,
        climatology_per_cell,
        cell_biomes,
        markov_first_lead=markov_first_lead,
        grid=grid,
    )
    biomes = tuple(str(b) for b in cell_biomes)
    activation_table = activation_crpss_by_biome_lead(fused_cases, observations_full, biomes, thresholds_by_biome, first_lead=0)
    clim_activation = activation_climatology_by_biome_lead(observations_full, biomes, thresholds_by_biome, first_lead=0)
    return lambdas, activation_table, clim_activation, fused_cases


# ---------------------------------------------------------------------------
# Componente Markov×ENSO operativo (ENS-001) para leads 1..24
# ---------------------------------------------------------------------------


def markov_enso_precipitation(
    current_phase: EnsoPhase | int,
    transition_matrix: np.ndarray,
    cell_biomes: Sequence[str],
    biome_climatology: Mapping[str, float],
    biome_factors: Mapping[str, Mapping[EnsoPhase, float]] = DEFAULT_BIOME_FACTORS,
    *,
    n_trajectories: int = 100,
    members_per_trajectory: int = 1,
    seed: int = 42,
) -> np.ndarray:
    """Ensemble Markov×ENSO (ENS-001) ``(miembros, 24 meses, celdas)``, leads 1..24.

    Delega en ``enso_scenarios``: trayectorias de fase desde la fase actual
    encadenando la matriz de transición + propagación a precipitación por
    celda/bioma con coherencia espacial. Determinista para ``seed`` dada.
    """
    trajectories = generate_phase_trajectories(current_phase, transition_matrix, n_trajectories=n_trajectories, horizon_months=MARKOV_HORIZON_MONTHS, seed=seed)
    ensemble = propagate_precipitation(
        trajectories,
        cell_biomes,
        biome_climatology,
        biome_factors,
        members_per_trajectory=members_per_trajectory,
        seed=seed,
    )
    # ENS-001 entrega (miembros, celdas, meses); aquí se trabaja (miembros, leads 1..24, celdas).
    return np.asarray(np.transpose(ensemble.precipitation, (0, 2, 1)), dtype=float)


# ---------------------------------------------------------------------------
# Fixture sintética etiquetada (imita la estructura BCSD; NO es el dataset WDCC)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class SyntheticBcsdFixture:
    """Hindcasts sintéticos con la estructura BCSD, etiquetados como tal.

    - ``bcsd_cases``: (casos, miembros, leads 0..6, celdas) — 25 miembros
      como el hindcast WDCC.
    - ``markov_cases``: (casos, miembros, leads 1..24, celdas).
    - ``observations``: (casos, leads 0..24, celdas), la «verdad» sintética.
    """

    bcsd_cases: np.ndarray
    markov_cases: np.ndarray
    observations: np.ndarray
    climatology_per_cell: np.ndarray
    cell_biomes: tuple[str, ...]
    label: str = "SYNTHETIC_FIXTURE — datos inventados con estructura BCSD, NO son SEAS5-BCSD real"

    @property
    def is_synthetic(self) -> bool:
        return True

    @property
    def bcsd_observations(self) -> np.ndarray:
        """Observaciones alineadas con los leads BCSD (0..6)."""
        return self.observations[:, : DYNAMIC_MAX_LEAD + 1]

    @property
    def markov_observations(self) -> np.ndarray:
        """Observaciones alineadas con los leads Markov (1..24)."""
        return self.observations[:, 1:]


def _lognormal_mean1(rng: np.random.Generator, sigma: float | np.ndarray, shape: tuple[int, ...]) -> np.ndarray:
    """Ruido multiplicativo lognormal de media 1 (varianza por celda/lead si sigma es array)."""
    if isinstance(sigma, np.ndarray):
        result: np.ndarray = np.asarray(np.exp(rng.normal(loc=-0.5 * sigma**2, scale=1.0, size=shape) * sigma), dtype=float)
        return result
    result = np.asarray(np.exp(rng.normal(loc=-0.5 * sigma**2, scale=sigma, size=shape)), dtype=float)
    return result


def make_synthetic_bcsd_fixture(
    *,
    seed: int = 42,
    n_cases: int = 24,
    n_members: int = 25,
    n_markov_members: int = 20,
    cell_biomes: Sequence[str] = ("savanna", "savanna", "semi_arid", "semi_arid", "rainforest", "rainforest"),
) -> SyntheticBcsdFixture:
    """Genera la fixture sintética: verdad con señal por bioma y skill decreciente.

    La «verdad» es climatología × ruido común + de celda. Los miembros BCSD
    se dispersan alrededor de la verdad con σ creciente en lead (más rápido
    en ``semi_arid``): el CRPSS por lead/bioma decae y cruza cero antes en
    ese bioma — precisamente lo que el gate debe detectar. Los miembros
    Markov conservan una fracción decreciente de la señal de la verdad
    sobre la climatología y acumulan un sesgo logarítmico creciente en lead
    (degradación a plazo del componente estadístico, para ejercitar el gate
    también en leads 7-24). Todo inventado: sirve para ejercitar la interfaz
    y el gate, no para afirmar skill real alguno.
    """
    biomes = _validate_cell_biomes(cell_biomes, len(tuple(cell_biomes)))
    unknown = [b for b in biomes if b not in SYNTHETIC_BIOME_CLIMATOLOGY]
    if unknown:
        raise ValueError(f"biomas sin climatología sintética: {unknown}")
    if n_cases < 1 or n_members < 1 or n_markov_members < 1:
        raise ValueError("se necesita ≥1 caso y ≥1 miembro por componente")
    n_cells = len(biomes)
    clim = np.array([SYNTHETIC_BIOME_CLIMATOLOGY[b] for b in biomes], dtype=float)
    sigma_slope = np.array([_SYNTHETIC_BCSD_SIGMA_SLOPE[b] for b in biomes], dtype=float)

    rng = np.random.default_rng(seed)
    total_var = 0.35**2 + 0.12**2
    common = rng.normal(0.0, 0.35, size=(n_cases, FUSED_MAX_LEAD + 1, 1))
    cell_noise = rng.normal(0.0, 0.12, size=(n_cases, FUSED_MAX_LEAD + 1, n_cells))
    truth = clim * np.exp(common + cell_noise - 0.5 * total_var)

    leads_bcsd = np.arange(DYNAMIC_MAX_LEAD + 1)
    sigma_bcsd = _SYNTHETIC_BCSD_SIGMA_BASE + np.outer(leads_bcsd, sigma_slope)  # (leads, celdas)
    bcsd_noise = np.exp(rng.normal(loc=-0.5 * sigma_bcsd**2, scale=1.0, size=(n_cases, n_members, DYNAMIC_MAX_LEAD + 1, n_cells)) * sigma_bcsd)
    bcsd_cases = truth[:, None, : DYNAMIC_MAX_LEAD + 1] * bcsd_noise

    leads_markov = np.arange(1, FUSED_MAX_LEAD + 1)
    shrink = 0.35 * np.exp(-(leads_markov - 1) / 10.0)
    bias = np.exp(-_SYNTHETIC_MARKOV_LOG_BIAS_PER_LEAD * (leads_markov - 1))
    centre = (clim + shrink[None, :, None] * (truth[:, 1:] - clim)) * bias[None, :, None]  # (casos, 24, celdas)
    markov_noise = _lognormal_mean1(rng, 0.42, (n_cases, n_markov_members, MARKOV_HORIZON_MONTHS, n_cells))
    markov_cases = centre[:, None] * markov_noise

    return SyntheticBcsdFixture(
        bcsd_cases=np.asarray(bcsd_cases, dtype=float),
        markov_cases=np.asarray(markov_cases, dtype=float),
        observations=np.asarray(truth, dtype=float),
        climatology_per_cell=clim,
        cell_biomes=biomes,
    )


# ---------------------------------------------------------------------------
# Sonda manual de acceso al WDCC (red acotada; nunca en tests ni en --demo)
# ---------------------------------------------------------------------------


def probe_wdcc_access(url: str = WDCC_LANDING_URL, *, timeout_s: float = 10.0) -> str:
    """Comprueba (acotado) si el WDCC permite descarga anónima del SEAS5-BCSD.

    GET de la landing y búsqueda del marcador de login que el propio WDCC
    incrusta sin sesión (``"downloadInfo":null`` /
    ``"Please login to check permission and download options"``). Devuelve
    el resultado literal como string; ante error de red, el error literal.
    Solo para uso manual (``--probe-wdcc``).
    """
    request = urllib.request.Request(url, headers={"User-Agent": "mal-data-climate CLIMATE-015 probe"})
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            status: int = int(getattr(response, "status", 200))
            body = response.read(262144).decode("utf-8", errors="ignore")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return f"WDCC sin acceso anónimo ({url}): {type(exc).__name__}: {exc}"
    if "Please login to check permission" in body:
        return f"WDCC requiere login para descargar ({url}, HTTP {status}): 'Please login to check permission and download options' (downloadInfo=null sin sesión)"
    return f"WDCC landing HTTP {status} sin marcador de login ({url}); la descarga real no se ha intentado"


# ---------------------------------------------------------------------------
# Demo sintética etiquetada
# ---------------------------------------------------------------------------


def _print_crpss_table(title: str, table: Mapping[str, Mapping[int, float]], leads: Sequence[int]) -> None:
    print(title)
    print(f"{'bioma':>12s} " + " ".join(f"L{lead:>4d}" for lead in leads))
    for biome, values in table.items():
        print(f"{biome:>12s} " + " ".join(f"{values.get(lead, float('nan')):5.2f}" for lead in leads))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m mal_data_climate.ml.seas5_bcsd",
        description="Fusión SEAS5-BCSD (0-6) + Markov×ENSO (7-24) con gate por bioma×lead (CLIMATE-015).",
    )
    parser.add_argument("--demo", action="store_true", help="ejecuta con la fixture sintética etiquetada (sin red)")
    parser.add_argument("--probe-wdcc", action="store_true", help="manual: sonda acotada de acceso al WDCC (red)")
    args = parser.parse_args(argv)

    if args.probe_wdcc:
        print(probe_wdcc_access())
        return 0
    if not args.demo:
        print("uso: --demo para la demo sintética etiquetada; --probe-wdcc para la sonda manual del WDCC")
        return 0

    print("DEMO SINTETICA — fixture sintetica etiquetada; NO demuestra skill real del SEAS5-BCSD")
    print("Base: Weber et al. 2026 ESSD 18:5259; datos DOI 10.26050/WDCC/SEAS5-BCSD (WDCC, requiere login).")
    fixture = make_synthetic_bcsd_fixture()
    print(f"\n{fixture.label}")
    print(f"BCSD {fixture.bcsd_cases.shape} (casos, miembros, leads 0-6, celdas); Markov {fixture.markov_cases.shape} (leads 1-24)")

    bcsd_table = crpss_by_biome_lead(fixture.bcsd_cases, fixture.bcsd_observations, fixture.climatology_per_cell, fixture.cell_biomes)
    _print_crpss_table("\nCRPSS BCSD sintético por bioma×lead (leads 0-6):", bcsd_table, range(DYNAMIC_MAX_LEAD + 1))

    print("\nACTIVATION (activación): mes activado si precipitación mensual >= umbral por bioma (mm/mes):")
    print(
        "  "
        + ", ".join(f"{b} >= {t:g}" for b, t in DEFAULT_ACTIVATION_THRESHOLDS_MM.items())
        + "  ·  CRPSS de activación = Brier skill vs climatología de activación"
    )
    bcsd_act_table = activation_crpss_by_biome_lead(fixture.bcsd_cases, fixture.bcsd_observations, fixture.cell_biomes)
    _print_crpss_table("CRPSS de ACTIVACIÓN BCSD sintético por bioma×lead (leads 0-6):", bcsd_act_table, range(DYNAMIC_MAX_LEAD + 1))

    lambdas, fused_table, fused_cases = fused_hindcast_crpss(
        fixture.bcsd_cases, fixture.markov_cases, fixture.observations, fixture.climatology_per_cell, fixture.cell_biomes
    )
    print("\nλ por bioma (OOS, grid 0..1 paso 0,1 — peso del dinámico BCSD):")
    for biome, lam in lambdas.items():
        print(f"  {biome:>12s} λ={lam:.1f}")
    _print_crpss_table(
        "CRPSS del fusionado sintético (sin gate) en leads clave:",
        fused_table,
        [0, 3, 6, 12, 24],
    )
    fused_act_table = activation_crpss_by_biome_lead(fused_cases, fixture.observations, fixture.cell_biomes)
    clim_act_table = activation_climatology_by_biome_lead(fixture.observations, fixture.cell_biomes)
    _print_crpss_table(
        "CRPSS de ACTIVACIÓN del fusionado sintético (sin gate) en leads clave:",
        fused_act_table,
        [0, 3, 6, 12, 24],
    )

    gate = BiomeLeadGate(fused_table)
    transition = np.array([[0.80, 0.15, 0.05], [0.10, 0.80, 0.10], [0.05, 0.15, 0.80]])
    markov_op = markov_enso_precipitation(
        EnsoPhase.NEUTRAL,
        transition,
        fixture.cell_biomes,
        SYNTHETIC_BIOME_CLIMATOLOGY,
        n_trajectories=60,
        members_per_trajectory=1,
        seed=7,
    )
    fused = fuse_bcsd_markov(fixture.bcsd_cases[0], markov_op, fixture.cell_biomes, fixture.climatology_per_cell, lambdas, gate)
    print(f"\nFusionado operativo(demo): ensemble {fused.ensemble.shape} (miembros BCSD, leads 0-24, celdas)")
    print("Leads degradados a climatología por el gate (CRPSS precipitación OOS ≤ 0):")
    for biome in dict.fromkeys(fixture.cell_biomes):
        degraded = fused.degraded_leads_by_biome.get(biome, ())
        print(f"  {biome:>12s} {list(degraded) if degraded else 'ninguno'}")

    act_forecast = activation_forecast(fused.ensemble, fixture.cell_biomes, gate=BiomeLeadGate(fused_act_table), climatology_activation=clim_act_table)
    print("Leads de ACTIVACIÓN degradados a climatología de activación por su gate (CRPSS activación OOS ≤ 0):")
    for biome in dict.fromkeys(fixture.cell_biomes):
        degraded_act = act_forecast.degraded_leads_by_biome.get(biome, ())
        print(f"  {biome:>12s} {list(degraded_act) if degraded_act else 'ninguno'}")
    print(
        "\nNota: todos los CRPSS anteriores (precipitación y activación) son sintéticos (fixture); no demuestran skill real. Ver docs/references/19-seas5-bcsd.md."
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
