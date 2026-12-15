"""Capa de observación por depresión desde clasificación de agua por píxel — OBS-001.

Convierte una serie temporal de clasificación binaria de agua (píxel a
píxel) en indicadores **por depresión/polígono**: onset, persistencia,
activaciones/año y fracción con agua, más una matriz de desacuerdo entre
el proxy estático GSW (occurrence) y el proxy temporal DW/DSWx.

Base literaria (ver ``docs/references/21-obs-s1.md`` para el detalle):

* **Dieng et al. 2024**: WRF-Hydro frente a Sentinel-1 con ~96 % de
  concordancia en presencia de agua; S1 ve a través de las nubes.
* **Slinski et al. 2025** (APWC, Landsat+S1): detecta agua en 22/22
  charcas, pero **falla por debajo de 1 ha**; supera a GSW en temporales.
* **Randriamihaja et al. 2025**: indicadores S1 por polígono (onset,
  duración, frecuencia); suelo de detección **< 0.04 ha**.
* **Khare et al. 2025**: Dynamic World (GSWE-DW) discrepa de Landsat
  GSWE en >50 % de ocurrencia — dos proxies «agua» no son intercambiables.
* **OPERA DSWx-S1** (DOI 10.5067/OPDSWS1-L3V1): 30 m, revisita 6-12 días,
  mínimo detectable **>3 ha y >200 m de ancho** (por defecto aquí).

Definiciones (todas configurables en :class:`ObservationConfig`):

* Fracción de agua de un polígono en un pase = píxeles agua-válidos /
  píxeles válidos del polígono. Si la cobertura válida cae bajo
  ``min_valid_fraction`` el pase es **ausente** (``None``), ni húmedo ni seco.
* Húmedo = fracción ≥ ``water_fraction_threshold`` (defecto 0.20).
* **Onset** = fecha del primer pase húmedo.
* **Persistencia inferida** entre pases irregulares: una racha son pases
  húmedos consecutivos sin un pase seco válido intermedio; los pases
  ausentes (nubes en óptico, speckle en S1→sin dato) **no rompen** la
  racha. Se asume continuidad entre dos pases húmedos separados por
  ≤ ``max_gap_days_for_continuity`` días (defecto 32); un hueco mayor
  rompe la racha porque no se puede afirmar agua continua sin observar.
  La persistencia máxima es una **cota inferior inclusiva**:
  ``(último pase húmedo − primer pase húmedo).days + 1``. Es decir, se
  afirma al menos ese span (el agua pudo empezar antes del primer pase
  y acabar después del último, hasta el pase seco vecino), nunca más.
* **Activaciones** = nº de rachas; **activaciones/año** = activaciones /
  años de span observado (``(último−primer pase).days / 365.25``; con un
  solo pase, el span se trata como 1 año y la tasa es el conteo).
* ``wet_fraction`` = fracción de pases válidos húmedos (frecuencia temporal);
  ``mean_water_fraction`` = media de la fracción espacial sobre pases válidos.

Suelo de detección: un polígono con ``area_m2 < min_area_m2`` (defecto
30 000 m² = 3 ha DSWx) o con ancho efectivo < ``min_width_m`` (defecto
200 m) se marca ``below_detection`` y **ningún indicador se reporta**
(onset/persistencia/activaciones/fracciones = ``None``): están por
debajo de lo que el producto puede afirmar, así que inventarlos sería
falso. El llamador puede bajar el suelo a los de la literatura
(``SLINSKI_DETECTION_FLOOR_M2`` = 1 ha; ``RANDRIAMIHAJA_DETECTION_FLOOR_M2``
= 0.04 ha) con métodos S1 propios a 10 m — pero entonces ya no es el
mínimo del producto DSWx y debe declararse.

Ancho efectivo: el explícito (``widths_m``) si se da; si no, el lado
menor de la caja envolvente × tamaño de píxel (proxy documentado del
ancho característico, no el círculo inscrito).

Lectura real (intento acotado, 2026-12-15): la metadata de
``OPERA_L3_DSWX-S1_V1`` en CMR/Earthdata es pública, pero los assets
viven en el bucket ``cumulus-protected``: sin login responden 303 a una
URL firmada y al seguirla **HTTP 401 «HTTP Basic: Access denied»**; en
este entorno no hay credenciales Earthdata/GEE. Dynamic World se sirve
vía Google Earth Engine, también con credencial. Por tanto **no hubo
lectura real**: el lector COG queda inyectable
(:func:`make_cog_series_reader`, rasterio perezoso, opener sustituible)
para cuando exista token. Los tests no usan red.

    python -m mal_data_climate.ml.s1_observations --demo   # sintético, etiquetado
"""

from __future__ import annotations

import argparse
import math
from collections.abc import Callable, Collection, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray

__all__ = [
    "DSWX_MIN_AREA_M2",
    "DSWX_MIN_WIDTH_M",
    "RANDRIAMIHAJA_DETECTION_FLOOR_M2",
    "SLINSKI_DETECTION_FLOOR_M2",
    "AgreementSummary",
    "DisagreementReport",
    "ObservationConfig",
    "ObservationRecord",
    "WaterSeries",
    "WetRun",
    "classify_water_band",
    "compute_disagreement",
    "compute_observation_layer",
    "find_wet_runs",
    "load_series_with_reader",
    "main",
    "make_cog_series_reader",
    "polygon_water_fraction_series",
    "run_demo",
    "static_reader",
]

#: Mínimo detectable DSWx-S1: área (3 ha) y ancho (200 m), OPERA L3.
DSWX_MIN_AREA_M2 = 30_000.0
DSWX_MIN_WIDTH_M = 200.0
#: Suelo de Slinski et al. 2025 (APWC): falla por debajo de 1 ha.
SLINSKI_DETECTION_FLOOR_M2 = 10_000.0
#: Suelo de Randriamihaja et al. 2025 (S1 por polígono): <0.04 ha no detectable.
RANDRIAMIHAJA_DETECTION_FLOOR_M2 = 400.0

DetectionStatus = Literal["detected", "below_detection"]
ProxyAgreement = Literal["acuerdo_agua", "acuerdo_seco", "solo_GSW", "solo_DSWx", "below_detection"]

#: Categorías de la columna ``proxy_agreement`` (sin la de suelo, que también puede aparecer).
PROXY_CATEGORIES: tuple[str, ...] = ("acuerdo_agua", "acuerdo_seco", "solo_GSW", "solo_DSWx")

BoolArray = NDArray[np.bool_]
IntArray = NDArray[np.int64]
FloatArray = NDArray[np.float64]


# ---------------------------------------------------------------------------
# Configuración y registros
# ---------------------------------------------------------------------------


def _finite(name: str, value: float) -> float:
    val = float(value)
    if not math.isfinite(val):
        raise ValueError(f"{name} debe ser finito; recibido {value!r}")
    return val


@dataclass(frozen=True)
class ObservationConfig:
    """Umbrales de la capa de observación.

    Atributos:
        water_fraction_threshold: fracción espacial mínima del polígono
            con agua para declarar un pase «húmedo» (0, 1]; defecto 0.20.
        min_valid_fraction: cobertura válida mínima del polígono para
            que un pase cuente como observación (0, 1]; bajo ella el
            pase es ausente (``None``), no seco.
        max_gap_days_for_continuity: hueco máximo (días) entre dos pases
            húmedos para inferir agua continua entre ellos.
        min_area_m2: suelo de detección por área (defecto DSWx: 3 ha).
        min_width_m: suelo de detección por ancho (defecto DSWx: 200 m).
        gsw_occurrence_threshold: occurrence GSW (0-1) a partir de la cual
            el proxy estático dice «agua» (defecto 0.10; sensible: con
            0.50 solo contaría agua casi permanente).
    """

    water_fraction_threshold: float = 0.20
    min_valid_fraction: float = 0.50
    max_gap_days_for_continuity: int = 32
    min_area_m2: float = DSWX_MIN_AREA_M2
    min_width_m: float = DSWX_MIN_WIDTH_M
    gsw_occurrence_threshold: float = 0.10

    def __post_init__(self) -> None:
        thr = _finite("water_fraction_threshold", self.water_fraction_threshold)
        if not 0.0 < thr <= 1.0:
            raise ValueError(f"water_fraction_threshold (umbral) debe estar en (0, 1]; recibido {thr}")
        mvf = _finite("min_valid_fraction", self.min_valid_fraction)
        if not 0.0 < mvf <= 1.0:
            raise ValueError(f"min_valid_fraction debe estar en (0, 1]; recibido {mvf}")
        if int(self.max_gap_days_for_continuity) < 1:
            raise ValueError(f"max_gap_days_for_continuity debe ser >= 1; recibido {self.max_gap_days_for_continuity}")
        area = _finite("min_area_m2", self.min_area_m2)
        if area < 0:
            raise ValueError(f"min_area_m2 negativo: {area}")
        width = _finite("min_width_m", self.min_width_m)
        if width < 0:
            raise ValueError(f"min_width_m negativo: {width}")
        gsw_thr = _finite("gsw_occurrence_threshold", self.gsw_occurrence_threshold)
        if not 0.0 <= gsw_thr <= 1.0:
            raise ValueError(f"gsw_occurrence_threshold debe estar en [0, 1]; recibido {gsw_thr}")


@dataclass(frozen=True)
class WetRun:
    """Racha de pases húmedos consecutivos (ver persistencia en el módulo)."""

    onset_date: date
    last_wet_date: date
    n_wet_observations: int

    @property
    def duration_days(self) -> int:
        """Cota inferior inclusiva: ``(último − primero).days + 1``."""
        return (self.last_wet_date - self.onset_date).days + 1


@dataclass(frozen=True)
class ObservationRecord:
    """Indicadores observados para una depresión/polígono.

    En ``below_detection`` todos los indicadores de agua son ``None``
    (nunca inventados); ``n_valid_observations`` sí se conserva como
    metadato de la serie. ``temporal_water`` = «al menos una racha»
    (binario frente al GSW estático); ``proxy_agreement`` es ``None``
    si falta GSW o no hay ningún pase válido.
    """

    label: int
    depression_id: str
    biome: str
    area_m2: float
    width_m: float
    n_pixels: int
    detection_status: DetectionStatus
    below_detection_reasons: tuple[str, ...]
    onset_date: date | None
    max_persistence_days: int | None
    n_activations: int | None
    activations_per_year: float | None
    wet_fraction: float | None
    mean_water_fraction: float | None
    n_valid_observations: int
    n_wet_observations: int | None
    gsw_occurrence_mean: float | None
    gsw_water: bool | None
    temporal_water: bool | None
    proxy_agreement: str | None

    @property
    def dswx_water(self) -> bool | None:
        """Alias de ``temporal_water`` (el proxy temporal DW/DSWx)."""
        return self.temporal_water

    @property
    def fraction_with_water(self) -> float | None:
        """Alias de ``wet_fraction`` (fracción temporal de pases húmedos)."""
        return self.wet_fraction


@dataclass(frozen=True)
class AgreementSummary:
    """Conteo y tasas de la matriz GSW vs temporal para un ámbito.

    Las tasas se calculan sobre ``n_comparable`` (detectables con
    categoría de acuerdo asignable); las ``below_detection`` y las sin
    GSW/datos se cuentan aparte y **no** entran en el denominador.
    """

    biome: str
    n_total: int
    n_below_detection: int
    n_without_comparable: int
    n_comparable: int
    n_acuerdo_agua: int
    n_acuerdo_seco: int
    n_solo_gsw: int
    n_solo_dswx: int

    @property
    def n_agreement(self) -> int:
        return self.n_acuerdo_agua + self.n_acuerdo_seco

    @property
    def n_disagreement(self) -> int:
        return self.n_solo_gsw + self.n_solo_dswx

    @property
    def agreement_rate(self) -> float | None:
        return self._rate(self.n_agreement)

    @property
    def disagreement_rate(self) -> float | None:
        return self._rate(self.n_disagreement)

    def _rate(self, numerator: int) -> float | None:
        if self.n_comparable == 0:
            return None
        return numerator / self.n_comparable


@dataclass(frozen=True)
class DisagreementReport:
    """Matriz de desacuerdo global y por bioma (biomas en orden alfabético)."""

    overall: AgreementSummary
    by_biome: dict[str, AgreementSummary]


# ---------------------------------------------------------------------------
# Validación de series
# ---------------------------------------------------------------------------


def _validate_dates(dates: Sequence[date], expected_len: int | None = None) -> tuple[date, ...]:
    out = tuple(dates)
    if not out:
        raise ValueError("dates vacío: se necesita al menos un pase")
    if expected_len is not None and len(out) != expected_len:
        raise ValueError(f"dates tiene longitud {len(out)} distinta del nº de pases {expected_len}")
    for prev, cur in zip(out, out[1:], strict=False):
        if not cur > prev:
            raise ValueError(f"dates debe ser estrictamente creciente; {prev} seguido de {cur}")
    return out


def _as_bool_stack(values: NDArray[Any], name: str) -> BoolArray:
    """Copia a booleano ``(T, H, W)``; acepta bool o enteros 0/1, nada más."""
    arr = np.asarray(values)
    if arr.dtype == bool:
        return np.array(arr, dtype=bool, copy=True)
    if arr.dtype.kind in "iu":
        if arr.size and not np.all(np.isin(arr, (0, 1))):
            raise ValueError(f"{name} entero debe tomar solo valores 0/1")
        return np.array(arr, dtype=bool, copy=True)
    raise ValueError(f"{name} debe ser booleano (o entero 0/1); recibido dtype {arr.dtype}")


def _validate_labels(labels: NDArray[Any]) -> IntArray:
    arr = np.asarray(labels)
    if arr.dtype.kind not in "iu":
        raise ValueError(f"labels debe ser un array de enteros (0 = fondo, >0 = depresión); recibido dtype {arr.dtype}")
    if arr.ndim != 2:
        raise ValueError(f"labels debe ser 2D; recibido shape {arr.shape}")
    if arr.size == 0:
        raise ValueError("labels está vacío")
    out = np.array(arr, dtype=np.int64, copy=True)
    if int(out.min()) < 0:
        raise ValueError("labels contiene valores negativos")
    return out


def _validate_series_shapes(
    labels: IntArray,
    dates: tuple[date, ...],
    water: NDArray[Any],
    valid: NDArray[Any] | None,
) -> tuple[BoolArray, BoolArray]:
    water_bool = _as_bool_stack(water, "water")
    if water_bool.ndim != 3:
        raise ValueError(f"water debe ser (pases, filas, cols); recibido shape {water_bool.shape}")
    if water_bool.shape[0] != len(dates) or water_bool.shape[1:] != labels.shape:
        raise ValueError(
            f"forma de water {water_bool.shape} incompatible con dates ({len(dates)}) y labels {labels.shape}"
        )
    if valid is None:
        valid_bool = np.ones(water_bool.shape, dtype=bool)
    else:
        valid_bool = _as_bool_stack(valid, "valid")
        if valid_bool.shape != water_bool.shape:
            raise ValueError(f"forma de valid {valid_bool.shape} distinta de water {water_bool.shape}")
    return water_bool, valid_bool


def _validate_gsw(gsw: NDArray[Any] | None, shape: tuple[int, int]) -> FloatArray | None:
    if gsw is None:
        return None
    arr = np.asarray(gsw, dtype=float)
    if arr.shape != shape:
        raise ValueError(f"forma de gsw_occurrence {arr.shape} distinta de labels {shape}")
    finite_vals = arr[np.isfinite(arr)]
    if finite_vals.size and (float(finite_vals.min()) < 0.0 or float(finite_vals.max()) > 1.0):
        raise ValueError("gsw_occurrence debe ser una fracción en [0, 1] (NaN permitido); ¿porcentaje 0-100?")
    return arr


# ---------------------------------------------------------------------------
# Fracciones por polígono y rachas
# ---------------------------------------------------------------------------


def polygon_water_fraction_series(
    labels: NDArray[Any],
    water: NDArray[Any],
    valid: NDArray[Any] | None,
    label: int,
    *,
    min_valid_fraction: float = 0.50,
) -> tuple[float | None, ...]:
    """Fracción de agua del polígono por pase (``None`` si cobertura insuficiente).

    Denominador: píxeles **válidos** del polígono en ese pase. Si
    ``válidos / total < min_valid_fraction`` el pase es ausente.
    """
    lab = _validate_labels(labels)
    if label <= 0 or label not in set(int(x) for x in np.unique(lab)):
        raise ValueError(f"label {label} no existe en labels (etiquetas presentes: {sorted(set(int(x) for x in np.unique(lab)) - {0})})")
    mvf = _finite("min_valid_fraction", min_valid_fraction)
    if not 0.0 < mvf <= 1.0:
        raise ValueError(f"min_valid_fraction debe estar en (0, 1]; recibido {mvf}")
    water_bool = _as_bool_stack(water, "water")
    if water_bool.ndim != 3 or water_bool.shape[1:] != lab.shape:
        raise ValueError(f"forma de water {water_bool.shape} incompatible con labels {lab.shape}")
    valid_bool = np.ones(water_bool.shape, dtype=bool) if valid is None else _as_bool_stack(valid, "valid")
    if valid_bool.shape != water_bool.shape:
        raise ValueError(f"forma de valid {valid_bool.shape} distinta de water {water_bool.shape}")

    mask = lab == label
    n_pixels = int(mask.sum())
    out: list[float | None] = []
    for t in range(water_bool.shape[0]):
        valid_mask = valid_bool[t] & mask
        n_valid = int(valid_mask.sum())
        if n_valid == 0 or n_valid / n_pixels < mvf:
            out.append(None)
        else:
            out.append(float(int((water_bool[t] & valid_mask).sum()) / n_valid))
    return tuple(out)


def find_wet_runs(dates: Sequence[date], wet: Sequence[bool | None], *, max_gap_days: int) -> tuple[WetRun, ...]:
    """Rachas de pases húmedos (``True``) con revisita irregular.

    Un pase seco válido (``False``) rompe la racha; un pase ausente
    (``None``) no. Entre dos pases húmedos se infiere continuidad solo
    si están a ≤ ``max_gap_days`` días; un hueco mayor abre racha nueva.
    """
    if int(max_gap_days) < 1:
        raise ValueError(f"max_gap_days debe ser >= 1; recibido {max_gap_days}")
    ds = _validate_dates(dates)
    if len(wet) != len(ds):
        raise ValueError(f"wet tiene longitud {len(wet)} distinta de dates ({len(ds)})")
    runs: list[WetRun] = []
    start: date | None = None
    last_wet: date | None = None
    count = 0

    def _close() -> None:
        nonlocal start, last_wet, count
        if start is not None and last_wet is not None:
            runs.append(WetRun(onset_date=start, last_wet_date=last_wet, n_wet_observations=count))
        start, last_wet, count = None, None, 0

    for day, flag in zip(ds, wet, strict=True):
        if flag is True:
            if start is None or last_wet is None or (day - last_wet).days > int(max_gap_days):
                _close()
                start = day
                count = 0
            last_wet = day
            count += 1
        elif flag is False:
            _close()
        # flag None (ausente): ni rompe ni extiende; el hueco se mide
        # entre pases húmedos vecinos cuando llegue el siguiente True.
    _close()
    return tuple(runs)


# ---------------------------------------------------------------------------
# Capa de observación
# ---------------------------------------------------------------------------


def _estimated_width_m(mask: np.ndarray, pixel_size_m: float) -> float:
    """Proxy de ancho: lado menor de la caja envolvente × tamaño de píxel."""
    rows = np.any(mask, axis=1)
    cols = np.any(mask, axis=0)
    n_rows = int(rows.sum())
    n_cols = int(cols.sum())
    return float(min(n_rows, n_cols) * pixel_size_m)


def compute_observation_layer(
    labels: NDArray[Any],
    dates: Sequence[date],
    water: NDArray[Any],
    *,
    valid: NDArray[Any] | None = None,
    pixel_area_m2: float = 900.0,
    config: ObservationConfig | None = None,
    biomes: dict[int, str] | None = None,
    widths_m: dict[int, float] | None = None,
    depression_ids: dict[int, str] | None = None,
    gsw_occurrence: NDArray[Any] | None = None,
) -> tuple[ObservationRecord, ...]:
    """Indicadores por depresión desde la serie de agua por píxel.

    Args:
        labels: rejilla ``(H, W)`` de enteros; 0 = fondo, >0 = id de polígono.
        dates: fechas de los pases, estrictamente crecientes.
        water: clasificación ``(T, H, W)`` booleana (o entera 0/1).
        valid: máscara ``(T, H, W)`` de píxeles válidos (nubes, nodata);
            ``None`` = todo válido.
        pixel_area_m2: área de píxel (DSWx 30 m → 900).
        biomes / widths_m / depression_ids: metadatos por etiqueta.
        gsw_occurrence: occurrence estática GSW ``(H, W)`` en [0, 1]
            (NaN = sin dato) para la matriz de desacuerdo.

    Devuelve un registro por etiqueta, ordenado por etiqueta.
    """
    cfg = config if config is not None else ObservationConfig()
    pixel_area = _finite("pixel_area_m2", pixel_area_m2)
    if pixel_area <= 0:
        raise ValueError(f"pixel_area_m2 debe ser > 0; recibido {pixel_area}")
    pixel_size_m = math.sqrt(pixel_area)
    lab = _validate_labels(labels)
    ds = _validate_dates(dates)
    water_bool, valid_bool = _validate_series_shapes(lab, ds, water, valid)
    gsw = _validate_gsw(gsw_occurrence, lab.shape)

    present = sorted(set(int(x) for x in np.unique(lab)) - {0})
    for name, mapping in (("biomes", biomes), ("widths_m", widths_m), ("depression_ids", depression_ids)):
        if mapping:
            unknown = sorted(set(mapping) - set(present))
            if unknown:
                raise ValueError(f"{name} contiene etiquetas ausentes en labels: {unknown}")
    if widths_m:
        for key, val in widths_m.items():
            if _finite(f"widths_m[{key}]", float(val)) <= 0:
                raise ValueError(f"widths_m[{key}] debe ser > 0; recibido {val}")
    if biomes:
        for biome_key, biome_val in biomes.items():
            if not str(biome_val).strip():
                raise ValueError(f"biomes[{biome_key}] vacío")

    span_days = (ds[-1] - ds[0]).days if len(ds) > 1 else 0
    records: list[ObservationRecord] = []
    for label in present:
        mask = lab == label
        n_pixels = int(mask.sum())
        area_m2 = n_pixels * pixel_area
        width_m = float(widths_m[label]) if widths_m and label in widths_m else _estimated_width_m(mask, pixel_size_m)
        biome = str(biomes[label]) if biomes and label in biomes else "unknown"
        dep_id = str(depression_ids[label]) if depression_ids and label in depression_ids else f"D{label}"

        reasons: list[str] = []
        if area_m2 < cfg.min_area_m2:
            reasons.append("area_below_min_detectable")
        if width_m < cfg.min_width_m:
            reasons.append("width_below_min_detectable")

        fractions = polygon_water_fraction_series(
            lab, water_bool, valid_bool, label, min_valid_fraction=cfg.min_valid_fraction
        )
        n_valid = sum(1 for f in fractions if f is not None)

        gsw_mean: float | None = None
        gsw_water: bool | None = None
        if gsw is not None:
            vals = gsw[mask]
            finite_vals = vals[np.isfinite(vals)]
            if finite_vals.size:
                gsw_mean = float(finite_vals.mean())
                gsw_water = bool(gsw_mean >= cfg.gsw_occurrence_threshold)

        if reasons:
            records.append(
                ObservationRecord(
                    label=label,
                    depression_id=dep_id,
                    biome=biome,
                    area_m2=float(area_m2),
                    width_m=float(width_m),
                    n_pixels=n_pixels,
                    detection_status="below_detection",
                    below_detection_reasons=tuple(reasons),
                    onset_date=None,
                    max_persistence_days=None,
                    n_activations=None,
                    activations_per_year=None,
                    wet_fraction=None,
                    mean_water_fraction=None,
                    n_valid_observations=n_valid,
                    n_wet_observations=None,
                    gsw_occurrence_mean=gsw_mean,
                    gsw_water=gsw_water,
                    temporal_water=None,
                    proxy_agreement="below_detection",
                )
            )
            continue

        if n_valid == 0:
            records.append(
                ObservationRecord(
                    label=label,
                    depression_id=dep_id,
                    biome=biome,
                    area_m2=float(area_m2),
                    width_m=float(width_m),
                    n_pixels=n_pixels,
                    detection_status="detected",
                    below_detection_reasons=(),
                    onset_date=None,
                    max_persistence_days=None,
                    n_activations=None,
                    activations_per_year=None,
                    wet_fraction=None,
                    mean_water_fraction=None,
                    n_valid_observations=0,
                    n_wet_observations=0,
                    gsw_occurrence_mean=gsw_mean,
                    gsw_water=gsw_water,
                    temporal_water=None,
                    proxy_agreement=None,
                )
            )
            continue

        wet_flags: list[bool | None] = [None if f is None else f >= cfg.water_fraction_threshold for f in fractions]
        runs = find_wet_runs(ds, wet_flags, max_gap_days=cfg.max_gap_days_for_continuity)
        n_wet = sum(1 for f in wet_flags if f is True)
        valid_fractions = [f for f in fractions if f is not None]
        temporal_water = len(runs) > 0
        span_years = span_days / 365.25 if span_days > 0 else 1.0
        if gsw_water is None or temporal_water is None:
            proxy: str | None = None
        elif gsw_water and temporal_water:
            proxy = "acuerdo_agua"
        elif not gsw_water and not temporal_water:
            proxy = "acuerdo_seco"
        elif gsw_water and not temporal_water:
            proxy = "solo_GSW"
        else:
            proxy = "solo_DSWx"

        records.append(
            ObservationRecord(
                label=label,
                depression_id=dep_id,
                biome=biome,
                area_m2=float(area_m2),
                width_m=float(width_m),
                n_pixels=n_pixels,
                detection_status="detected",
                below_detection_reasons=(),
                onset_date=runs[0].onset_date if runs else None,
                max_persistence_days=max((r.duration_days for r in runs), default=0),
                n_activations=len(runs),
                activations_per_year=len(runs) / span_years,
                wet_fraction=n_wet / n_valid,
                mean_water_fraction=float(np.mean(valid_fractions)) if valid_fractions else None,
                n_valid_observations=n_valid,
                n_wet_observations=n_wet,
                gsw_occurrence_mean=gsw_mean,
                gsw_water=gsw_water,
                temporal_water=temporal_water,
                proxy_agreement=proxy,
            )
        )
    return tuple(records)


# ---------------------------------------------------------------------------
# Matriz de desacuerdo GSW (estático) vs DW/DSWx (temporal)
# ---------------------------------------------------------------------------


def _summarize(records: Sequence[ObservationRecord], biome: str) -> AgreementSummary:
    counts = {"acuerdo_agua": 0, "acuerdo_seco": 0, "solo_GSW": 0, "solo_DSWx": 0}
    n_below = 0
    n_without = 0
    for rec in records:
        if rec.proxy_agreement == "below_detection":
            n_below += 1
        elif rec.proxy_agreement in counts:
            counts[rec.proxy_agreement] += 1
        else:
            n_without += 1
    return AgreementSummary(
        biome=biome,
        n_total=len(records),
        n_below_detection=n_below,
        n_without_comparable=n_without,
        n_comparable=sum(counts.values()),
        n_acuerdo_agua=counts["acuerdo_agua"],
        n_acuerdo_seco=counts["acuerdo_seco"],
        n_solo_gsw=counts["solo_GSW"],
        n_solo_dswx=counts["solo_DSWx"],
    )


def compute_disagreement(records: Sequence[ObservationRecord]) -> DisagreementReport:
    """Matriz de desacuerdo global y por bioma desde los registros.

    Categorías por depresión: ``acuerdo_agua`` (GSW y temporal dicen
    agua), ``acuerdo_seco`` (ambos secos), ``solo_GSW`` y ``solo_DSWx``.
    Las ``below_detection`` se cuentan aparte y quedan fuera de las tasas.
    """
    recs = tuple(records)
    by_biome: dict[str, AgreementSummary] = {}
    for biome in sorted({r.biome for r in recs}):
        subset = [r for r in recs if r.biome == biome]
        by_biome[biome] = _summarize(subset, biome)
    return DisagreementReport(overall=_summarize(recs, "ALL"), by_biome=by_biome)


# ---------------------------------------------------------------------------
# Lector real inyectable (COG DSWx-S1 / Dynamic World), sin red en tests
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class WaterSeries:
    """Serie temporal de agua lista para :func:`compute_observation_layer`."""

    dates: tuple[date, ...]
    water: NDArray[Any]
    valid: NDArray[Any] | None = None
    pixel_area_m2: float = 900.0
    source: str = "injected"

    def __post_init__(self) -> None:
        ds = _validate_dates(self.dates)
        water_bool = _as_bool_stack(np.asarray(self.water), "water")
        if water_bool.ndim != 3:
            raise ValueError(f"water debe ser (pases, filas, cols); recibido shape {water_bool.shape}")
        if water_bool.shape[0] != len(ds):
            raise ValueError(f"water tiene {water_bool.shape[0]} pases y dates {len(ds)}")
        valid_bool: BoolArray | None = None
        if self.valid is not None:
            valid_bool = _as_bool_stack(np.asarray(self.valid), "valid")
            if valid_bool.shape != water_bool.shape:
                raise ValueError(f"forma de valid {valid_bool.shape} distinta de water {water_bool.shape}")
        pixel_area = _finite("pixel_area_m2", self.pixel_area_m2)
        if pixel_area <= 0:
            raise ValueError(f"pixel_area_m2 debe ser > 0; recibido {pixel_area}")
        object.__setattr__(self, "dates", ds)
        object.__setattr__(self, "water", water_bool)
        object.__setattr__(self, "valid", valid_bool)
        object.__setattr__(self, "pixel_area_m2", pixel_area)


#: Lector inyectable: cualquier callable que devuelva una WaterSeries.
WaterSeriesReader = Callable[..., WaterSeries]


def static_reader(series: WaterSeries) -> WaterSeriesReader:
    """Lector constante: devuelve siempre la misma serie (tests / fixtures)."""

    def _read(*args: object, **kwargs: object) -> WaterSeries:
        return series

    return _read


def load_series_with_reader(reader: WaterSeriesReader, *args: object, **kwargs: object) -> WaterSeries:
    """Invoca un lector inyectado y verifica que devuelve una WaterSeries."""
    result = reader(*args, **kwargs)
    if not isinstance(result, WaterSeries):
        raise TypeError(f"el lector debe devolver WaterSeries; devolvió {type(result).__name__}")
    return result


def classify_water_band(
    values: NDArray[Any],
    *,
    water_values: Collection[int],
    nodata_values: Collection[int] = (),
) -> tuple[BoolArray, BoolArray]:
    """Mapea una banda cruda de clasificación a (water, valid) booleanos.

    El mapeo valor→clase depende del producto y versión (p. ej. la banda
    WTR de DSWx-S1 o la clase de Dynamic World): lo fija el llamador con
    ``water_values``/``nodata_values``; aquí no se hardcodea ningún ATBD.
    NaN en bandas flotantes es siempre inválido.
    """
    water_set = {int(v) for v in water_values}
    nodata_set = {int(v) for v in nodata_values}
    if not water_set:
        raise ValueError("water_values vacío: sin valores de agua no hay clasificación")
    overlap = water_set & nodata_set
    if overlap:
        raise ValueError(f"water_values y nodata_values deben ser disjuntos; solape: {sorted(overlap)}")
    arr = np.asarray(values)
    valid = np.ones(arr.shape, dtype=bool)
    if arr.dtype.kind == "f":
        valid &= np.isfinite(arr)
    if nodata_set:
        valid &= ~np.isin(arr, sorted(nodata_set))
    water = np.isin(arr, sorted(water_set)) & valid
    return np.array(water, dtype=bool, copy=True), valid


def make_cog_series_reader(
    *,
    band: int | str,
    water_values: Collection[int],
    nodata_values: Collection[int] = (),
    pixel_area_m2: float = 900.0,
    opener: Callable[[str], AbstractContextManager[Any]] | None = None,
) -> Callable[[Sequence[tuple[str, date]]], WaterSeries]:
    """Factoría de lector COG real (rasterio perezoso; opener inyectable).

    El lector recibe pares ``(url, fecha)`` de COGs ya resueltos por el
    llamador (p. ej. assets de OPERA DSWx-S1 vía CMR, o exports de
    Dynamic World) y lee la banda indicada con
    ``classify_water_band``. La URL se pasa tal cual al opener: con el
    opener por defecto rasterio abre el COG por rangos HTTP
    (``https://…`` o ``/vsicurl/…``). Sin credenciales, los assets
    ``cumulus-protected`` de PODAAC responden 401 (ver docstring del
    módulo): el llamador aporta URLs firmadas/token en su opener.
    """
    if isinstance(band, int) and band < 1:
        raise ValueError(f"band entero debe ser >= 1; recibido {band}")
    if not {int(v) for v in water_values}:
        raise ValueError("water_values vacío: sin valores de agua no hay clasificación")
    if {int(v) for v in water_values} & {int(v) for v in nodata_values}:
        raise ValueError("water_values y nodata_values deben ser disjuntos")

    def _open(url: str) -> AbstractContextManager[Any]:
        if opener is not None:
            return opener(url)
        import rasterio  # import perezoso: sin red ni extra geo en tests

        return rasterio.open(url)  # type: ignore[no-any-return]

    def reader(url_dates: Sequence[tuple[str, date]]) -> WaterSeries:
        pairs = tuple(url_dates)
        if not pairs:
            raise ValueError("sin pares (url, fecha) que leer")
        ds = _validate_dates(tuple(d for _, d in pairs))
        waters: list[BoolArray] = []
        valids: list[BoolArray] = []
        shape: tuple[int, ...] | None = None
        for url, _day in pairs:
            with _open(url) as src:
                raw = np.asarray(src.read(band))
            water_arr, valid_arr = classify_water_band(raw, water_values=water_values, nodata_values=nodata_values)
            if shape is None:
                shape = water_arr.shape
            elif water_arr.shape != shape:
                raise ValueError(f"ventana COG de forma distinta en {url}: {water_arr.shape} != {shape}")
            waters.append(water_arr)
            valids.append(valid_arr)
        return WaterSeries(
            dates=ds,
            water=np.stack(waters),
            valid=np.stack(valids),
            pixel_area_m2=pixel_area_m2,
            source=f"cog:{band}",
        )

    return reader


# ---------------------------------------------------------------------------
# Demo sintética etiquetada
# ---------------------------------------------------------------------------


def _synthetic_demo_case() -> tuple[
    IntArray, tuple[date, ...], BoolArray, BoolArray, FloatArray, dict[int, str], dict[int, str]
]:
    """Fixture SINTÉTICA: 5 depresiones inventadas, revisita de 6 días en 2024.

    D1 (guinean, 9 ha): dos rachas húmedas, GSW alto -> acuerdo_agua.
    D2 (sudan, 9 ha): nunca húmeda, GSW bajo -> acuerdo_seco.
    D3 (sudan, 9 ha): nunca húmeda en 2024, GSW alto -> solo_GSW.
    D4 (guinean, 0.36 ha): agua sintética siempre, pero below_detection.
    D5 (sahel, 9 ha): una racha, GSW nulo -> solo_DSWx.
    El pase de índice 10 es inválido en toda la rejilla (ausente simulado).
    """
    labels = np.zeros((30, 44), dtype=np.int64)
    labels[1:11, 1:11] = 1
    labels[1:11, 13:23] = 2
    labels[1:11, 25:35] = 3
    labels[13:15, 1:3] = 4
    labels[13:23, 13:23] = 5
    dates = tuple(date(2024, 1, 1) + timedelta(days=6 * i) for i in range(61))
    water = np.zeros((61, 30, 44), dtype=bool)
    water[5:15, 1:11, 1:11] = True
    water[40:46, 1:11, 1:11] = True
    water[10:21, 13:23, 13:23] = True
    water[0:31, 13:15, 1:3] = True  # D4: agua sintética que el suelo de detección suprime
    valid = np.ones((61, 30, 44), dtype=bool)
    valid[10, :, :] = False
    gsw = np.zeros((30, 44), dtype=float)
    gsw[labels == 1] = 0.65
    gsw[labels == 2] = 0.02
    gsw[labels == 3] = 0.55
    gsw[labels == 4] = 0.40
    gsw[labels == 5] = 0.01
    biomes = {1: "guinean", 2: "sudan", 3: "sudan", 4: "guinean", 5: "sahel"}
    ids = {1: "D1", 2: "D2", 3: "D3", 4: "D4", 5: "D5"}
    return labels, dates, water, valid, gsw, biomes, ids


def _fmt_pct(value: float | None) -> str:
    return "-" if value is None else f"{value:.3f}"


def _fmt_date(value: date | None) -> str:
    return "-" if value is None else value.isoformat()


def _summary_line(summary: AgreementSummary) -> str:
    return (
        f"{summary.biome}: n_total={summary.n_total} comparable={summary.n_comparable} "
        f"below_detection={summary.n_below_detection} sin_proxy={summary.n_without_comparable} "
        f"acuerdo_agua={summary.n_acuerdo_agua} acuerdo_seco={summary.n_acuerdo_seco} "
        f"solo_GSW={summary.n_solo_gsw} solo_DSWx={summary.n_solo_dswx} "
        f"agreement_rate={_fmt_pct(summary.agreement_rate)} disagreement_rate={_fmt_pct(summary.disagreement_rate)}"
    )


def run_demo() -> str:
    """Informe del demo con fixture sintética, etiquetado como tal."""
    labels, dates, water, valid, gsw, biomes, ids = _synthetic_demo_case()
    cfg = ObservationConfig()
    records = compute_observation_layer(
        labels,
        dates,
        water,
        valid=valid,
        pixel_area_m2=900.0,
        config=cfg,
        biomes=biomes,
        depression_ids=ids,
        gsw_occurrence=gsw,
    )
    report = compute_disagreement(records)
    lines: list[str] = [
        "DEMO SINTÉTICA — fixture inventada en código (5 depresiones, revisita 6 días, 2024; pase 10 inválido)",
        "ESTO NO es una lectura real: no hay S1/DW/DSWx reales. Sólo verifica la capa de observación.",
        "Config: umbral agua=0.20, cobertura válida≥0.50, continuidad≤32 días, suelo DSWx 3 ha/200 m, "
        "GSW occurrence≥0.10 = agua (proxy estático).",
        "",
        "Indicadores por depresión (persistencia = cota inferior inclusiva entre pases húmedos):",
    ]
    for rec in records:
        if rec.detection_status == "below_detection":
            lines.append(
                f"  {rec.depression_id} biome={rec.biome} area_ha={rec.area_m2 / 10_000:.2f} "
                f"status=below_detection motivos={','.join(rec.below_detection_reasons)} "
                "onset=- persistencia=- activaciones=- wet_fraction=- proxy=below_detection"
            )
        else:
            lines.append(
                f"  {rec.depression_id} biome={rec.biome} area_ha={rec.area_m2 / 10_000:.2f} "
                f"status=detected onset={_fmt_date(rec.onset_date)} "
                f"persistencia_max_dias={rec.max_persistence_days} activaciones={rec.n_activations} "
                f"activaciones/año={rec.activations_per_year if rec.activations_per_year is None else round(rec.activations_per_year, 3)} "
                f"wet_fraction={_fmt_pct(rec.wet_fraction)} mean_water_fraction={_fmt_pct(rec.mean_water_fraction)} "
                f"gsw={_fmt_pct(rec.gsw_occurrence_mean)} proxy={rec.proxy_agreement}"
            )
    lines += ["", "Matriz de desacuerdo GSW (estático) vs temporal DW/DSWx:"]
    lines.append("  " + _summary_line(report.overall))
    for biome in sorted(report.by_biome):
        lines.append("  " + _summary_line(report.by_biome[biome]))
    lines += [
        "",
        "Lectura: D4 (0.36 ha) tiene agua sintética siempre pero queda below_detection: con el suelo DSWx "
        "las charcas <3 ha (la mayoría de hábitats de Anopheles) no se afirman; bajar el suelo exige método "
        "S1 propio (Slinski <1 ha falla; Randriamihaja llega a 0.04 ha) y declararlo.",
        "FIN DEMO SINTÉTICA — pendiente lectura real con token Earthdata/GEE vía make_cog_series_reader.",
    ]
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    """CLI: ``python -m mal_data_climate.ml.s1_observations --demo`` (fixture sintética)."""
    parser = argparse.ArgumentParser(description="Capa de observación S1/DW por depresión (demo sintética etiquetada)")
    parser.add_argument("--demo", action="store_true", help="ejecuta la demo con fixture sintética etiquetada")
    args = parser.parse_args(argv)
    if not args.demo:
        parser.print_help()
        return 0
    print(run_demo())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
