"""Corrección de sesgo por quantile mapping (QM-BC) antes que filtro de partículas (CLIMATE-016).

Base bibliográfica (ver ``docs/references/17-qm-bc.md``):

- Tanguy et al. (2025), *HESS* 29:1587 (DOI 10.5194/hess-29-1587-2025): la
  corrección de sesgo por quantile mapping mejora de forma generalizada a
  todos los leads; el particle filter solo mejora sutilmente a lead corto y
  colapsa con pocos miembros. **Orden obligatorio: BC primero, PF después.**
- El Gharamti et al. (2024), *HESS* 28:3133 (DOI 10.5194/hess-28-3133-2024):
  una covarianza climatológica de fondo evita el colapso del ensemble. Aquí
  el particle filter existente (CLIMATE-008) es categórico (sin matriz de
  covarianza), así que el análogo aplicado es encoger la probabilidad PF
  hacia la climatología del estrato cuando el ESS colapsa (ver
  ``particle_filter_probabilities``).

Qué hace este módulo:

1. QM empírico por bioma×mes para **probabilidades de activación**: ajusta,
   por estrato, el mapeo ``F_ref^{-1}(F_fcst(p))`` estimado **solo con train**
   (out-of-sample: fit en train, apply en validación; nunca fit con
   validación). La referencia ``reference`` debe ser la distribución train
   de probabilidades de activación observadas/no sesgadas (p. ej. el ensemble
   de reanálisis o la frecuencia empírica suavizada del periodo train), no el
   binario crudo por caso.
   - Ceros/abundancia: los empates (masa en 0) se resuelven con rango medio
     (``u_mid`` entre el cuantil inferior y superior del valor), así que todos
     los forecasts iguales reciben la misma corrección —determinista— y un
     exceso de ceros en forecast frente a referencia se desinfla hacia
     valores pequeños positivos (y viceversa).
   - Colas/extremos: ``np.interp`` satura fuera del rango train, luego el
     mapeo está acotado a ``[min_ref, max_ref] ⊆ [0, 1]``. Es una **deflación**
     deliberada de extremos fuera de rango: un forecast train-extremo no
     puede salir del rango de referencia train (no hay extrapolación).
2. Evaluación walk-forward sobre una fixture **sintética etiquetada**:
   probabilidades Monte Carlo sesgadas por bioma×mes con sesgo conocido
   (escala+desplazamiento afín por estrato). Reporta ΔCRPSS(BC vs crudo) por
   bioma×mes×lead, por lead (1-3) y global agregado. No demuestra skill real.
3. Kill-criterion del PF: compara el particle filter existente (CLIMATE-008)
   contra BC en leads 1-3 y devuelve veredicto en código
   ``pf_justified = ΔCRPSS(PF vs BC) >= 0.02``. Guarda anti-colapso simple:
   exige ``n_particles >= MIN_PARTICLES_PF`` (si no, fallback a BC) y si el
   ESS tras corregir cae bajo el umbral de resampling ya presente en
   ``ParticleFilter`` (0.5·N), encoge la probabilidad hacia la climatología
   (fallback climatológico tipo El Gharamti) antes de resamplear.

    python -m mal_data_climate.ml.qm_bc --demo          # sintético, etiquetado
"""

from __future__ import annotations

import argparse
import math
from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np

from mal_data_climate.ml.particle_filter import ParticleFilter

#: Leads evaluados (1-3 meses).
LEADS_EVALUATED: tuple[int, ...] = (1, 2, 3)
#: Umbral del kill-criterion del PF: ΔCRPSS(PF vs BC) mínimo para justificarlo.
PF_JUSTIFICATION_THRESHOLD = 0.02
#: Nº mínimo de partículas del PF; por debajo se cae a BC (el PF colapsa, Tanguy 2025).
MIN_PARTICLES_PF = 20
#: Umbral ESS (fracción de N) bajo el que se encoge PF→climatología y se resamplea.
#: Coincide con ``ParticleFilter.resample_threshold`` por defecto (CLIMATE-008).
ESS_THRESHOLD = 0.5
#: Miembros Monte Carlo de la fixture sintética (frecuencia = miembros activos / M).
MC_MEMBERS = 40
#: Biomas de la fixture (mismos nombres que CLIMATE-009).
SYNTHETIC_BIOMES: tuple[str, ...] = ("guinean", "sudan", "sahel")
#: Meses de la fixture.
SYNTHETIC_MONTHS: tuple[int, ...] = tuple(range(1, 13))
#: Sesgo conocido por bioma de la fixture: (escala, desplazamiento) afín sobre p_true.
_BIOME_BIAS: dict[str, tuple[float, float]] = {
    "guinean": (1.30, 0.07),  # sobre-forecast
    "sudan": (0.62, -0.04),  # infra-forecast (deflación)
    "sahel": (1.65, 0.10),  # sobre-forecast fuerte + muchos ceros
}
#: Activación media base por bioma de la fixture.
_BIOME_MEAN_ACTIVATION: dict[str, float] = {"guinean": 0.45, "sudan": 0.30, "sahel": 0.15}


# ---------------------------------------------------------------------------
# Validación
# ---------------------------------------------------------------------------


def _validate_probabilities(values: np.ndarray, name: str) -> np.ndarray:
    arr = np.asarray(values, dtype=float)
    if arr.size == 0:
        raise ValueError(f"{name} no puede estar vacío")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contiene valores no finitos")
    if float(arr.min()) < 0.0 or float(arr.max()) > 1.0:
        raise ValueError(f"{name} debe estar en [0, 1], recibido rango [{float(arr.min())}, {float(arr.max())}]")
    return arr


def _validate_biomes(biomes: Sequence[str] | np.ndarray, n_expected: int) -> tuple[str, ...]:
    if isinstance(biomes, str):
        raise ValueError("biomes debe ser una secuencia de biomas, no una sola cadena")
    out = tuple(str(b) for b in biomes)
    if len(out) != n_expected:
        raise ValueError(f"biomes debe tener longitud {n_expected}, recibido {len(out)}")
    if any(not b for b in out):
        raise ValueError("biomes contiene cadenas vacías")
    return out


def _validate_months(months: Sequence[int] | np.ndarray, n_expected: int) -> tuple[int, ...]:
    arr = np.asarray(months, dtype=float)
    if arr.shape != (n_expected,):
        raise ValueError(f"months debe tener longitud {n_expected}, recibido shape {arr.shape}")
    if not np.all(np.isfinite(arr)) or not np.all(arr == np.floor(arr)):
        raise ValueError("months debe contener enteros en [1, 12]")
    out = tuple(int(m) for m in arr)
    if any(not 1 <= m <= 12 for m in out):
        raise ValueError(f"months fuera de [1, 12]: {out}")
    return out


def _validate_binary(observations: np.ndarray, name: str = "observations") -> np.ndarray:
    arr = np.asarray(observations, dtype=float)
    if arr.size == 0:
        raise ValueError(f"{name} no puede estar vacío")
    if not np.all(np.isfinite(arr)) or not np.all((arr == 0.0) | (arr == 1.0)):
        raise ValueError(f"{name} debe ser binario (0/1) para CRPS de Bernoulli")
    return arr


# ---------------------------------------------------------------------------
# QM empírico por estrato (bioma×mes)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class StratumQuantileMap:
    """Mapeo cuantil-cuantil empírico de un estrato (o del pool global).

    ``forecast_values`` son los valores forecast únicos ordenados train y
    ``forecast_u_mid`` su posición media en la CDF empírica train
    (``(#{<v} + #{<=v}) / (2n)``): los empates —en particular la masa en
    cero— colapsan a un único punto, sin aleatoriedad. ``reference_sorted``
    / ``reference_u`` son la distribución de referencia train con posiciones
    de trazado ``(i+0.5)/n_ref``. Evaluar fuera de ``forecast_values`` satura
    (``np.interp``) al extremo de referencia más cercano: colas acotadas a
    ``[min_ref, max_ref] ⊆ [0, 1]`` con deflación de extremos fuera de rango.
    """

    biome: str
    month: int
    forecast_values: np.ndarray
    forecast_u_mid: np.ndarray
    reference_sorted: np.ndarray
    reference_u: np.ndarray
    n_train: int
    zero_fraction_forecast: float
    zero_fraction_reference: float

    def apply(self, values: np.ndarray) -> np.ndarray:
        """Aplica el mapeo a probabilidades (cualquier shape), salida en [0, 1]."""
        arr = _validate_probabilities(values, "probabilities")
        u = np.interp(arr.ravel(), self.forecast_values, self.forecast_u_mid)
        corrected = np.interp(u, self.reference_u, self.reference_sorted)
        result: np.ndarray = np.clip(corrected, 0.0, 1.0).reshape(arr.shape)
        return result


def _build_map(biome: str, month: int, forecast: np.ndarray, reference: np.ndarray) -> StratumQuantileMap:
    fcst_sorted = np.sort(forecast)
    ref_sorted = np.sort(reference)
    n = len(fcst_sorted)
    unique_values, first_idx, counts = np.unique(fcst_sorted, return_index=True, return_counts=True)
    # Posición media en la CDF para cada valor único (empates/ceros incluidos).
    u_mid = (first_idx + 0.5 * counts) / n
    reference_u = (np.arange(len(ref_sorted), dtype=float) + 0.5) / len(ref_sorted)
    return StratumQuantileMap(
        biome=biome,
        month=month,
        forecast_values=unique_values.astype(float),
        forecast_u_mid=u_mid.astype(float),
        reference_sorted=ref_sorted.astype(float),
        reference_u=reference_u,
        n_train=int(n),
        zero_fraction_forecast=float(np.mean(forecast == 0.0)),
        zero_fraction_reference=float(np.mean(reference == 0.0)),
    )


@dataclass
class QuantileMappingBiasCorrector:
    """QM-BC empírico por bioma×mes, ajustado solo con train.

    ``fit`` recibe exclusivamente datos train (forecast sesgado y referencia
    observada/no sesgada del mismo periodo). ``transform`` aplica el mapeo a
    datos nuevos (validación) sin tocarlo: cambiar la validación no cambia el
    mapeo. Estratos no vistos en train caen al pool global train (``global_map``).
    """

    mappings: dict[tuple[str, int], StratumQuantileMap] = field(default_factory=dict)
    global_map: StratumQuantileMap | None = None

    @classmethod
    def fit(
        cls,
        biomes: Sequence[str] | np.ndarray,
        months: Sequence[int] | np.ndarray,
        forecast: np.ndarray,
        reference: np.ndarray,
    ) -> QuantileMappingBiasCorrector:
        """Ajusta un mapeo por bioma×mes con datos **train** (nunca validación).

        ``forecast`` y ``reference`` son probabilidades en [0, 1] por caso train,
        alineadas por posición; ``reference`` es la probabilidad de activación
        observada/no sesgada del periodo train para cada caso.
        """
        fcst = _validate_probabilities(np.asarray(forecast, dtype=float).ravel(), "forecast (train)")
        ref = _validate_probabilities(np.asarray(reference, dtype=float).ravel(), "reference (train)")
        if fcst.shape != ref.shape:
            raise ValueError(f"forecast y reference train deben tener igual longitud, recibido {fcst.shape} vs {ref.shape}")
        if fcst.size < 2:
            raise ValueError("se necesitan ≥2 casos train para estimar un cuantil empírico")
        biome_tuple = _validate_biomes(biomes, len(fcst))
        month_tuple = _validate_months(months, len(fcst))

        groups: dict[tuple[str, int], list[int]] = {}
        for idx, key in enumerate(zip(biome_tuple, month_tuple, strict=True)):
            groups.setdefault(key, []).append(idx)

        mappings: dict[tuple[str, int], StratumQuantileMap] = {}
        for (biome, month), idxs in groups.items():
            sel = np.array(idxs, dtype=int)
            mappings[(biome, month)] = _build_map(biome, month, fcst[sel], ref[sel])
        corrector = cls(mappings=mappings, global_map=_build_map("__global__", 0, fcst, ref))
        return corrector

    def _map_for(self, biome: str, month: int) -> StratumQuantileMap:
        mapping = self.mappings.get((biome, month))
        if mapping is not None:
            return mapping
        if self.global_map is None:
            raise ValueError("corrector no ajustado: llama a fit() con datos train antes de transform()")
        return self.global_map

    def transform_one(self, probability: float, biome: str, month: int) -> float:
        """Corrige una probabilidad suelta de un estrato (fallback global si no visto)."""
        arr = _validate_probabilities(np.array([probability], dtype=float), "probability")
        _validate_months(np.array([month]), 1)
        return float(self._map_for(biome, month).apply(arr)[0])

    def transform(
        self,
        probabilities: np.ndarray,
        biomes: Sequence[str] | np.ndarray,
        months: Sequence[int] | np.ndarray,
    ) -> np.ndarray:
        """Corrige probabilidades 1D (por caso) o 2D ``(casos, leads)``.

        En 2D, ``biomes``/``months`` son por caso (el estrato del caso aplica a
        todos sus leads, como en la fixture). La salida conserva la shape y
        está en [0, 1]. Estratos no vistos usan el pool global train.
        """
        arr = _validate_probabilities(np.asarray(probabilities, dtype=float), "probabilities")
        if arr.ndim == 1:
            flat = arr
            flat_biomes = _validate_biomes(biomes, len(arr))
            flat_months = _validate_months(months, len(arr))
        elif arr.ndim == 2:
            flat = arr.ravel()
            case_biomes = _validate_biomes(biomes, arr.shape[0])
            case_months = _validate_months(months, arr.shape[0])
            flat_biomes = tuple(b for b in case_biomes for _ in range(arr.shape[1]))
            flat_months = tuple(m for m in case_months for _ in range(arr.shape[1]))
        else:
            raise ValueError(f"probabilities debe ser 1D o 2D (casos, leads), recibido shape {arr.shape}")

        corrected = np.empty_like(flat)
        groups: dict[tuple[str, int], list[int]] = {}
        for idx, key in enumerate(zip(flat_biomes, flat_months, strict=True)):
            groups.setdefault(key, []).append(idx)
        for (biome, month), idxs in groups.items():
            sel = np.array(idxs, dtype=int)
            corrected[sel] = self._map_for(biome, month).apply(flat[sel])
        return corrected.reshape(arr.shape)

    # Alias legibles en el pipeline: ``correct`` == ``transform`` (fit solo train).
    def correct(
        self,
        probabilities: np.ndarray,
        biomes: Sequence[str] | np.ndarray,
        months: Sequence[int] | np.ndarray,
    ) -> np.ndarray:
        return self.transform(probabilities, biomes, months)

    def apply(
        self,
        probabilities: np.ndarray,
        biomes: Sequence[str] | np.ndarray,
        months: Sequence[int] | np.ndarray,
    ) -> np.ndarray:
        return self.transform(probabilities, biomes, months)

    def strata(self) -> tuple[tuple[str, int], ...]:
        """Estratos con mapeo propio (sin contar el pool global)."""
        return tuple(sorted(self.mappings.keys()))


# ---------------------------------------------------------------------------
# CRPS de Bernoulli y CRPSS
# ---------------------------------------------------------------------------


def bernoulli_crps(probabilities: np.ndarray, observations: np.ndarray) -> np.ndarray:
    """CRPS de un pronóstico Bernoulli: con ``X ~ Bern(p)`` e ``y ∈ {0,1}``,

    ``CRPS = E|X−y| − ½E|X−X'| = (p − y)²`` (coincide con el Brier score).
    """
    probs = _validate_probabilities(np.asarray(probabilities, dtype=float), "probabilities")
    obs = _validate_binary(observations)
    if obs.shape != probs.shape:
        obs = np.broadcast_to(obs, probs.shape)
    result: np.ndarray = (probs - obs) ** 2
    return result


def crpss(probabilities: np.ndarray, observations: np.ndarray, climatology: np.ndarray | float) -> float:
    """CRPSS = ``1 − CRPS/CRPS_clim`` acumulado (pooled) sobre los casos dados.

    ``climatology`` es la probabilidad climatológica train (escalar o array
    broadcastable, por estrato). Si ``CRPS_clim == 0`` el skill no es definible
    y se devuelve 0.0.
    """
    probs = _validate_probabilities(np.asarray(probabilities, dtype=float), "probabilities")
    obs = _validate_binary(observations)
    if obs.shape != probs.shape:
        obs = np.broadcast_to(obs, probs.shape)
        probs = np.broadcast_to(probs, obs.shape) if probs.shape != obs.shape else probs
    clim = np.asarray(climatology, dtype=float)
    if clim.shape != obs.shape:
        clim = np.broadcast_to(clim, obs.shape)
    _validate_probabilities(clim, "climatology")
    crps_clim = float(np.mean((clim - obs) ** 2))
    if crps_clim == 0.0 or not math.isfinite(crps_clim):
        return 0.0
    return 1.0 - float(np.mean((probs - obs) ** 2)) / crps_clim


def delta_crpSS(
    new_probabilities: np.ndarray,
    baseline_probabilities: np.ndarray,
    observations: np.ndarray,
    climatology: np.ndarray | float,
) -> float:
    """ΔCRPSS(pooled) = CRPSS(nuevo) − CRPSS(baseline) sobre los mismos casos."""
    return crpss(new_probabilities, observations, climatology) - crpss(baseline_probabilities, observations, climatology)


# ---------------------------------------------------------------------------
# Fixture sintética etiquetada (sesgo conocido por bioma×mes)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SyntheticFixture:
    """Probabilidades MC sesgadas por bioma×mes con sesgo conocido (sintético).

    Una fila = un caso (estrato bioma×mes); columnas = leads 1-3.
    ``p_true`` es la probabilidad latente (solo para generar; el QM nunca la
    ve en validación), ``forecast_raw`` la frecuencia MC sesgada,
    ``reference_prob`` la frecuencia MC no sesgada (referencia QM solo en
    train) y ``observations`` el binario Bern(p_true). ``is_train`` marca el
    corte walk-forward: ``fit`` solo toca filas train.
    """

    biomes: np.ndarray
    months: np.ndarray
    leads: tuple[int, ...]
    p_true: np.ndarray
    forecast_raw: np.ndarray
    reference_prob: np.ndarray
    observations: np.ndarray
    is_train: np.ndarray
    bias_table: dict[tuple[str, int], tuple[float, float]]
    seed: int


def _bias_scale_shift(biome: str, month: int) -> tuple[float, float]:
    scale, shift = _BIOME_BIAS[biome]
    seasonal_scale = 1.0 + 0.12 * math.cos(2.0 * math.pi * (month - 1) / 12.0)
    seasonal_shift = 0.02 * math.sin(2.0 * math.pi * (month - 1) / 12.0)
    return scale * seasonal_scale, shift + seasonal_shift


def _sigmoid(x: float) -> float:
    clipped = max(-30.0, min(30.0, x))
    return 1.0 / (1.0 + math.exp(-clipped))


def generate_synthetic_fixture(
    seed: int = 42,
    n_train_per_stratum: int = 30,
    n_valid_per_stratum: int = 20,
    biomes: Sequence[str] = SYNTHETIC_BIOMES,
    months: Sequence[int] = SYNTHETIC_MONTHS,
    leads: Sequence[int] = LEADS_EVALUATED,
) -> SyntheticFixture:
    """Genera la fixture etiquetada: ``raw_latent = clip(scale·p_true + shift)`` por bioma×mes.

    ``p_true`` por caso sigue un logit-AR(1) entre leads (ρ=0.6, σ=0.85) sobre
    la media del estrato, para que la observación del lead anterior informe
    (débilmente) al PF secuencial. ``forecast_raw``/``reference_prob`` son
    frecuencias de ``MC_MEMBERS`` sorteos Bern(raw_latent)/Bern(p_true).
    Determinista dada ``seed``.
    """
    if n_train_per_stratum < 3 or n_valid_per_stratum < 1:
        raise ValueError(f"n_train_per_stratum ≥3 y n_valid_per_stratum ≥1, recibido {n_train_per_stratum}/{n_valid_per_stratum}")
    biome_tuple = tuple(str(b) for b in biomes)
    if not biome_tuple or any(b not in _BIOME_BIAS for b in biome_tuple):
        raise ValueError(f"biomes de la fixture deben estar en {sorted(_BIOME_BIAS)}, recibido {biome_tuple}")
    month_tuple = tuple(int(m) for m in months)
    if not month_tuple or any(not 1 <= m <= 12 for m in month_tuple):
        raise ValueError(f"months de la fixture fuera de [1, 12]: {month_tuple}")
    lead_tuple = tuple(int(lead) for lead in leads)
    if not lead_tuple:
        raise ValueError("leads no puede estar vacío")

    rng = np.random.default_rng(seed)
    n_leads = len(lead_tuple)
    rho, sigma = 0.6, 0.85
    innov_sd = math.sqrt(1.0 - rho**2)

    bias_table: dict[tuple[str, int], tuple[float, float]] = {(b, m): _bias_scale_shift(b, m) for b in biome_tuple for m in month_tuple}

    case_biomes: list[str] = []
    case_months: list[int] = []
    train_flags: list[bool] = []
    p_true_rows: list[np.ndarray] = []
    raw_rows: list[np.ndarray] = []
    ref_rows: list[np.ndarray] = []
    obs_rows: list[np.ndarray] = []

    # Orden: primero todos los casos train, después la validación OOS.
    plan: list[tuple[str, int, bool]] = [(b, m, True) for b in biome_tuple for m in month_tuple for _ in range(n_train_per_stratum)] + [
        (b, m, False) for b in biome_tuple for m in month_tuple for _ in range(n_valid_per_stratum)
    ]
    for biome, month, is_train in plan:
        seasonal_mean = _BIOME_MEAN_ACTIVATION[biome] + 0.18 * math.sin(2.0 * math.pi * (month - 4) / 12.0)
        mean_p = max(0.06, min(0.78, seasonal_mean))
        mu_logit = math.log(mean_p / (1.0 - mean_p))
        scale, shift = bias_table[(biome, month)]
        z = float(rng.standard_normal())
        p_row = np.empty(n_leads)
        raw_row = np.empty(n_leads)
        ref_row = np.empty(n_leads)
        obs_row = np.empty(n_leads)
        for li in range(n_leads):
            if li > 0:
                z = rho * z + innov_sd * float(rng.standard_normal())
            p_true = _sigmoid(mu_logit + sigma * z)
            raw_latent = max(0.0, min(1.0, scale * p_true + shift))
            p_row[li] = p_true
            raw_row[li] = rng.binomial(MC_MEMBERS, raw_latent) / MC_MEMBERS
            ref_row[li] = rng.binomial(MC_MEMBERS, p_true) / MC_MEMBERS
            obs_row[li] = 1.0 if rng.random() < p_true else 0.0
        case_biomes.append(biome)
        case_months.append(month)
        train_flags.append(is_train)
        p_true_rows.append(p_row)
        raw_rows.append(raw_row)
        ref_rows.append(ref_row)
        obs_rows.append(obs_row)

    return SyntheticFixture(
        biomes=np.array(case_biomes),
        months=np.array(case_months, dtype=int),
        leads=lead_tuple,
        p_true=np.array(p_true_rows),
        forecast_raw=np.array(raw_rows),
        reference_prob=np.array(ref_rows),
        observations=np.array(obs_rows),
        is_train=np.array(train_flags, dtype=bool),
        bias_table=bias_table,
        seed=int(seed),
    )


# ---------------------------------------------------------------------------
# Evaluación walk-forward: QM-BC vs crudo
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class WalkForwardResult:
    """ΔCRPSS(BC vs crudo) walk-forward OOS sobre la fixture (leads 1-3)."""

    delta_crpSS_by_biome_month_lead: dict[tuple[str, int, int], float]
    delta_crpSS_by_biome_month: dict[tuple[str, int], float]
    delta_crpSS_by_lead: dict[int, float]
    delta_crpSS_global: float
    crpSS_raw_by_lead: dict[int, float]
    crpSS_bc_by_lead: dict[int, float]
    crpSS_raw_global: float
    crpSS_bc_global: float
    climatology_by_stratum: dict[tuple[str, int], float]
    climatology_valid: np.ndarray
    corrector: QuantileMappingBiasCorrector
    corrected_valid: np.ndarray
    n_train_cases: int
    n_valid_cases: int


def evaluate_walk_forward(fixture: SyntheticFixture) -> WalkForwardResult:
    """Fit QM solo con casos train; evalúa ΔCRPSS(BC−crudo) OOS en validación.

    La climatología CRPSS es la frecuencia observada **train** por estrato
    (fallback: media train global). Nunca se ajusta nada con validación:
    ``reference_prob``/``observations`` de validación no entran en ``fit`` ni
    en la climatología (las observaciones de validación solo puntúan).
    """
    train_mask = fixture.is_train
    valid_mask = ~train_mask
    if not np.any(train_mask) or not np.any(valid_mask):
        raise ValueError("la fixture necesita casos train y de validación")
    n_leads = fixture.forecast_raw.shape[1]

    train_biomes = tuple(str(b) for b in fixture.biomes[train_mask])
    train_months = tuple(int(m) for m in fixture.months[train_mask])
    valid_biomes_arr = fixture.biomes[valid_mask]
    valid_months_arr = fixture.months[valid_mask]

    global_clim = float(np.mean(fixture.observations[train_mask]))
    climatology_by_stratum: dict[tuple[str, int], float] = {}
    for biome, month in sorted(set(zip(train_biomes, train_months, strict=True))):
        sel = np.array([b == biome and m == month for b, m in zip(train_biomes, train_months, strict=True)])
        climatology_by_stratum[(biome, month)] = float(np.mean(fixture.observations[train_mask][sel]))

    corrector = QuantileMappingBiasCorrector.fit(
        biomes=tuple(b for b in train_biomes for _ in range(n_leads)),
        months=tuple(m for m in train_months for _ in range(n_leads)),
        forecast=fixture.forecast_raw[train_mask].ravel(),
        reference=fixture.reference_prob[train_mask].ravel(),
    )

    raw_valid = fixture.forecast_raw[valid_mask]
    obs_valid = fixture.observations[valid_mask]
    corrected_valid = corrector.transform(raw_valid, valid_biomes_arr, valid_months_arr)
    clim_valid = np.array(
        [[climatology_by_stratum.get((str(b), int(m)), global_clim) for _ in range(n_leads)] for b, m in zip(valid_biomes_arr, valid_months_arr, strict=True)],
        dtype=float,
    )

    delta_global = delta_crpSS(corrected_valid, raw_valid, obs_valid, clim_valid)
    result_by_lead: dict[int, float] = {}
    raw_by_lead: dict[int, float] = {}
    bc_by_lead: dict[int, float] = {}
    for li, lead in enumerate(fixture.leads):
        result_by_lead[int(lead)] = delta_crpSS(corrected_valid[:, li], raw_valid[:, li], obs_valid[:, li], clim_valid[:, li])
        raw_by_lead[int(lead)] = crpss(raw_valid[:, li], obs_valid[:, li], clim_valid[:, li])
        bc_by_lead[int(lead)] = crpss(corrected_valid[:, li], obs_valid[:, li], clim_valid[:, li])

    delta_by_stratum: dict[tuple[str, int], float] = {}
    delta_by_stratum_lead: dict[tuple[str, int, int], float] = {}
    for biome in sorted({str(b) for b in valid_biomes_arr}):
        for month in sorted({int(m) for m in valid_months_arr}):
            sel = np.array([(str(b) == biome and int(m) == month) for b, m in zip(valid_biomes_arr, valid_months_arr, strict=True)])
            if not np.any(sel):
                continue
            delta_by_stratum[(biome, month)] = delta_crpSS(corrected_valid[sel], raw_valid[sel], obs_valid[sel], clim_valid[sel])
            for li, lead in enumerate(fixture.leads):
                delta_by_stratum_lead[(biome, month, int(lead))] = delta_crpSS(
                    corrected_valid[sel, li], raw_valid[sel, li], obs_valid[sel, li], clim_valid[sel, li]
                )

    return WalkForwardResult(
        delta_crpSS_by_biome_month_lead=delta_by_stratum_lead,
        delta_crpSS_by_biome_month=delta_by_stratum,
        delta_crpSS_by_lead=result_by_lead,
        delta_crpSS_global=float(delta_global),
        crpSS_raw_by_lead=raw_by_lead,
        crpSS_bc_by_lead=bc_by_lead,
        crpSS_raw_global=crpss(raw_valid, obs_valid, clim_valid),
        crpSS_bc_global=crpss(corrected_valid, obs_valid, clim_valid),
        climatology_by_stratum=climatology_by_stratum,
        climatology_valid=clim_valid,
        corrector=corrector,
        corrected_valid=corrected_valid,
        n_train_cases=int(np.sum(train_mask)),
        n_valid_cases=int(np.sum(valid_mask)),
    )


# ---------------------------------------------------------------------------
# Particle filter (existente, CLIMATE-008) y kill-criterion vs BC
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PfProbabilities:
    """Probabilidades de activación del PF secuencial sobre la validación."""

    probs: np.ndarray
    n_particles: int
    min_particles_required: int
    fallback_fraction: float
    ess_shrinkage_fraction: float
    mean_ess_fraction: float


def particle_filter_probabilities(
    bc_probabilities: np.ndarray,
    observations: np.ndarray,
    climatology: np.ndarray | float,
    *,
    n_particles: int = 40,
    seed: int = 2025,
    ess_threshold: float = ESS_THRESHOLD,
) -> PfProbabilities:
    """Probabilidades PF (``ParticleFilter`` existente) por caso×lead, secuencial.

    Cada caso lleva un ``ParticleFilter`` de 3 estados (activación = estado 2,
    húmedo) cuyas partículas iniciales se sortean desde la probabilidad BC del
    primer lead y transicionan con persistencia 0.80 hacia la distribución
    climatológica del estrato. Antes de cada lead >1 se corrige con la
    observación del lead anterior (``correct_with_observation``, CLIMATE-008)
    —el PF recibe así información secuencial que BC no usa— y se resamplea si el
    ESS cae bajo ``ess_threshold·N`` (resampling ya implementado en
    ``ParticleFilter.resample``).

    Guardas anti-colapso (documentadas, no modifican ``particle_filter.py``):

    - ``n_particles < MIN_PARTICLES_PF``: no se ejecuta el PF; fallback a la
      probabilidad BC (``fallback_fraction == 1``). Tanguy et al.: con pocos
      miembros el PF colapsa.
    - ESS tras corregir bajo el umbral: encoge la probabilidad PF hacia la
      climatología del estrato (``blend = 0.5 + 0.5·ESS/(threshold·N)``) antes
      de resamplear — análogo categórico al fallback de covarianza
      climatológica de El Gharamti et al. (2024); no es una covarianza EnKF.
    """
    bc = _validate_probabilities(np.asarray(bc_probabilities, dtype=float), "bc_probabilities")
    if bc.ndim != 2:
        raise ValueError(f"bc_probabilities debe ser 2D (casos, leads), recibido shape {bc.shape}")
    obs = _validate_binary(np.asarray(observations, dtype=float))
    if obs.shape != bc.shape:
        raise ValueError(f"observations debe tener shape {bc.shape}, recibido {obs.shape}")
    clim_arr = np.asarray(climatology, dtype=float)
    if clim_arr.shape != bc.shape:
        clim_arr = np.broadcast_to(clim_arr, bc.shape)
    _validate_probabilities(clim_arr, "climatology")
    if not 0.0 < ess_threshold <= 1.0:
        raise ValueError(f"ess_threshold debe estar en (0, 1], recibido {ess_threshold}")

    n_cases, n_leads = bc.shape
    probs = np.array(bc, dtype=float, copy=True)
    if n_particles < MIN_PARTICLES_PF:
        return PfProbabilities(
            probs=probs,
            n_particles=int(n_particles),
            min_particles_required=MIN_PARTICLES_PF,
            fallback_fraction=1.0,
            ess_shrinkage_fraction=0.0,
            mean_ess_fraction=0.0,
        )

    rng = np.random.default_rng(seed)
    ess_fractions: list[float] = []
    shrinkage_hits = 0
    shrinkage_total = 0
    for case_idx in range(n_cases):
        p_bc_first = float(bc[case_idx, 0])
        clim_case = float(clim_arr[case_idx, 0])
        pf = ParticleFilter(n_particles=int(n_particles), n_steps=n_leads, n_states=3, resample_threshold=float(ess_threshold))

        def initial_fn(_particle_idx: int, _p: float = p_bc_first) -> int:
            draw = float(rng.random())
            if draw < _p:
                return 2
            return 1 if draw < _p + 0.25 * (1.0 - _p) else 0

        def transition_fn(_particle_idx: int, _t: int, prev_state: int, _clim: float = clim_case) -> int:
            if rng.random() < 0.80:
                return int(prev_state)
            draw = float(rng.random())
            if draw < _clim:
                return 2
            return 1 if draw < _clim + 0.25 * (1.0 - _clim) else 0

        pf.simulate_initial(transition_fn, initial_fn, rng)
        for lead_idx in range(n_leads):
            ess_fraction = 1.0
            if lead_idx > 0:
                observed_state = 2 if obs[case_idx, lead_idx - 1] == 1.0 else 0
                pf.correct_with_observation(observed_state, step=lead_idx - 1)
                ess_fraction = float(pf.n_eff) / float(n_particles)
                pf.resample(rng)
            ess_fractions.append(ess_fraction)
            pdf_obj: dict[str, object] = pf.predict_pdf(step=lead_idx)
            pdf = np.asarray(pdf_obj["pdf"], dtype=float)
            p_pf = float(pdf[2])
            if lead_idx > 0:
                shrinkage_total += 1
                if ess_fraction < ess_threshold:
                    blend = 0.5 + 0.5 * (ess_fraction / ess_threshold)
                    p_pf = blend * p_pf + (1.0 - blend) * clim_case
                    shrinkage_hits += 1
            probs[case_idx, lead_idx] = max(0.0, min(1.0, p_pf))

    return PfProbabilities(
        probs=probs,
        n_particles=int(n_particles),
        min_particles_required=MIN_PARTICLES_PF,
        fallback_fraction=0.0,
        ess_shrinkage_fraction=float(shrinkage_hits / shrinkage_total) if shrinkage_total else 0.0,
        mean_ess_fraction=float(np.mean(ess_fractions)) if ess_fractions else 0.0,
    )


@dataclass(frozen=True)
class PfKillCriterionResult:
    """Veredicto del kill-criterion PF vs BC en leads 1-3 (agregado y por lead)."""

    pf_justified: bool
    delta_crpSS_pf_vs_bc_global: float
    delta_crpSS_by_lead: dict[int, float]
    crpSS_pf_by_lead: dict[int, float]
    crpSS_bc_by_lead: dict[int, float]
    crpSS_pf_global: float
    crpSS_bc_global: float
    threshold: float


def evaluate_pf_kill_criterion(
    pf_probabilities: np.ndarray,
    bc_probabilities: np.ndarray,
    observations: np.ndarray,
    climatology: np.ndarray | float,
    *,
    leads: Sequence[int] = LEADS_EVALUATED,
    threshold: float = PF_JUSTIFICATION_THRESHOLD,
) -> PfKillCriterionResult:
    """Kill-criterion: ``pf_justified = ΔCRPSS(PF vs BC) >= 0.02`` (pooled leads 1-3).

    Devuelve el veredicto en código (``pf_justified``) junto al Δ global y por
    lead. Si ``pf_justified`` es False, por Tanguy et al. (2025) el PF **no**
    se activa: se queda BC. Las probabilidades deben ser ``(casos, leads)``.
    """
    pf = _validate_probabilities(np.asarray(pf_probabilities, dtype=float), "pf_probabilities")
    bc = _validate_probabilities(np.asarray(bc_probabilities, dtype=float), "bc_probabilities")
    if pf.shape != bc.shape or pf.ndim != 2:
        raise ValueError(f"pf/bc probabilities deben ser 2D de igual shape, recibido {pf.shape} vs {bc.shape}")
    obs = _validate_binary(np.asarray(observations, dtype=float))
    if obs.shape != pf.shape:
        raise ValueError(f"observations debe tener shape {pf.shape}, recibido {obs.shape}")
    lead_tuple = tuple(int(lead) for lead in leads)
    if len(lead_tuple) != pf.shape[1]:
        raise ValueError(f"leads debe tener {pf.shape[1]} entradas, recibido {lead_tuple}")

    delta_global = delta_crpSS(pf, bc, obs, climatology)
    # pf_justified = ΔCRPSS(PF vs BC) >= 0.02
    pf_justified = bool(delta_global >= threshold)

    delta_by_lead: dict[int, float] = {}
    pf_by_lead: dict[int, float] = {}
    bc_by_lead: dict[int, float] = {}
    clim_arr = np.asarray(climatology, dtype=float)
    if clim_arr.shape != pf.shape:
        clim_arr = np.broadcast_to(clim_arr, pf.shape)
    for li, lead in enumerate(lead_tuple):
        delta_by_lead[lead] = delta_crpSS(pf[:, li], bc[:, li], obs[:, li], clim_arr[:, li])
        pf_by_lead[lead] = crpss(pf[:, li], obs[:, li], clim_arr[:, li])
        bc_by_lead[lead] = crpss(bc[:, li], obs[:, li], clim_arr[:, li])

    return PfKillCriterionResult(
        pf_justified=pf_justified,
        delta_crpSS_pf_vs_bc_global=float(delta_global),
        delta_crpSS_by_lead=delta_by_lead,
        crpSS_pf_by_lead=pf_by_lead,
        crpSS_bc_by_lead=bc_by_lead,
        crpSS_pf_global=crpss(pf, obs, clim_arr),
        crpSS_bc_global=crpss(bc, obs, clim_arr),
        threshold=float(threshold),
    )


@dataclass(frozen=True)
class SyntheticEvaluation:
    """Evaluación sintética completa: fixture + walk-forward BC + PF + veredicto."""

    fixture: SyntheticFixture
    walk_forward: WalkForwardResult
    pf_probabilities: PfProbabilities
    pf_verdict: PfKillCriterionResult


def run_synthetic_evaluation(
    seed: int = 42,
    n_train_per_stratum: int = 30,
    n_valid_per_stratum: int = 20,
    pf_n_particles: int = 30,
    pf_seed: int = 2025,
) -> SyntheticEvaluation:
    """Fixture etiquetada → QM-BC walk-forward → PF secuencial → kill-criterion."""
    fixture = generate_synthetic_fixture(seed=seed, n_train_per_stratum=n_train_per_stratum, n_valid_per_stratum=n_valid_per_stratum)
    walk_forward = evaluate_walk_forward(fixture)
    valid_mask = ~fixture.is_train
    pf_probs = particle_filter_probabilities(
        walk_forward.corrected_valid,
        fixture.observations[valid_mask],
        walk_forward.climatology_valid,
        n_particles=pf_n_particles,
        seed=pf_seed,
    )
    verdict = evaluate_pf_kill_criterion(
        pf_probs.probs,
        walk_forward.corrected_valid,
        fixture.observations[valid_mask],
        walk_forward.climatology_valid,
        leads=fixture.leads,
    )
    return SyntheticEvaluation(fixture=fixture, walk_forward=walk_forward, pf_probabilities=pf_probs, pf_verdict=verdict)


# ---------------------------------------------------------------------------
# Demo (sintético etiquetado)
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m mal_data_climate.ml.qm_bc",
        description="QM-BC por bioma×mes antes que particle filter (CLIMATE-016).",
    )
    parser.add_argument("--demo", action="store_true", help="ejecuta con fixture sintética etiquetada")
    parser.add_argument("--seed", type=int, default=42, help="semilla de la fixture sintética (default 42)")
    args = parser.parse_args(argv)

    if not args.demo:
        print("uso: --demo para datos sintéticos")
        return 0

    evaluation = run_synthetic_evaluation(seed=int(args.seed))
    walk = evaluation.walk_forward
    verdict = evaluation.pf_verdict

    print("CLIMATE-016 QM-BC — DEMO SINTÉTICO ETIQUETADO (no demuestra skill real)")
    print(f"casos train/validación: {walk.n_train_cases}/{walk.n_valid_cases} (biomas×meses×leads 1-3)")
    print(f"ΔCRPSS global BC vs crudo (agregado leads 1-3): {walk.delta_crpSS_global:+.4f}")
    print(f"CRPSS crudo global: {walk.crpSS_raw_global:+.4f} | CRPSS BC global: {walk.crpSS_bc_global:+.4f}")
    for lead in evaluation.fixture.leads:
        print(
            f"  lead {lead}: ΔCRPSS BC vs crudo {walk.delta_crpSS_by_lead[int(lead)]:+.4f} "
            f"(crudo {walk.crpSS_raw_by_lead[int(lead)]:+.4f} -> BC {walk.crpSS_bc_by_lead[int(lead)]:+.4f})"
        )
    print("ΔCRPSS BC vs crudo por bioma×mes (agregado leads 1-3):")
    for (biome, month), delta in sorted(walk.delta_crpSS_by_biome_month.items()):
        print(f"  {biome} m={month:02d}: {delta:+.4f}")
    pf = evaluation.pf_probabilities
    print(
        f"PF secuencial: n_particles={pf.n_particles} fallback={pf.fallback_fraction:.2f} "
        f"shrinkage_ESS={pf.ess_shrinkage_fraction:.2f} ESS_mean={pf.mean_ess_fraction:.2f}"
    )
    print(f"ΔCRPSS PF vs BC (agregado leads 1-3): {verdict.delta_crpSS_pf_vs_bc_global:+.4f}")
    for lead, delta in sorted(verdict.delta_crpSS_by_lead.items()):
        print(f"  lead {lead}: ΔCRPSS PF vs BC {delta:+.4f}")
    print(f"pf_justified={verdict.pf_justified} (umbral ΔCRPSS >= {verdict.threshold:.2f}; Tanguy 2025: BC primero, PF después)")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
