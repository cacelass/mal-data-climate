"""Walk-forward temporal estricto y benchmarks sin fuga.

Definición de ``origin`` (invariante anti-fuga de todo el módulo):

- ``origin`` es un índice exclusivo: los datos disponibles para emitir un
  pronóstico son ``values[:origin]`` (índices ``< origin``).
- El objetivo a horizonte ``h`` (1-based) es ``values[origin + h - 1]``.
- Por tanto todo ajuste (climatología, regresiones, persistencia) en un
  origen usa solo fechas ``< fecha[origin]``. Perturbar valores en
  ``>= origin`` no puede cambiar el pronóstico emitido en ese origen.

Este módulo no conoce fuentes de datos: trabaja sobre cualquier serie
mensual (fechas + valores) que le pase quien llama, real o sintética.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd

__all__ = [
    "MonthClimatology",
    "climatology_forecast",
    "generate_origins",
    "months_of",
    "persistence_forecast",
    "temporal_masks",
    "train_eval_split",
]

# Arrays 1-D float64 usados en toda la evaluación. Parametrizado para
# ``mypy --strict`` (sin ``np.ndarray`` pelado).
FloatArray = np.ndarray[tuple[int], np.dtype[np.float64]]
BoolArray = np.ndarray[tuple[int], np.dtype[np.bool_]]


def _months(dates: pd.DatetimeIndex) -> list[int]:
    return [int(m) for m in dates.month]


@dataclass(frozen=True)
class MonthClimatology:
    """Climatología mensual (media y desviación por mes del año).

    Se calcula **solo** con el periodo de entrenamiento que se le pasa a
    :meth:`fit`. Si un mes no tiene observaciones en entrenamiento se usa
    el resumen global del entrenamiento (fallback documentado), nunca
    datos futuros.
    """

    means: tuple[float, ...]
    stds: tuple[float, ...]
    counts: tuple[int, ...]

    def __post_init__(self) -> None:
        if not (len(self.means) == len(self.stds) == len(self.counts) == 12):
            raise ValueError("means/stds/counts deben tener longitud 12 (un valor por mes)")

    @classmethod
    def fit(cls, dates: pd.DatetimeIndex, values: FloatArray) -> MonthClimatology:
        """Ajusta la climatología mensual solo con ``values`` de entrenamiento."""
        if len(dates) == 0:
            raise ValueError("climatología: fechas de entrenamiento vacías")
        if len(dates) != len(values):
            raise ValueError(f"climatología: len(dates)={len(dates)} != len(values)={len(values)}")
        if not bool(np.all(np.isfinite(values))):
            raise ValueError("climatología: values contiene NaN o infinitos")
        months = _months(dates)
        global_mean = float(np.mean(values))
        global_std = float(np.std(values)) if len(values) > 1 else 0.0
        means: list[float] = []
        stds: list[float] = []
        counts: list[int] = []
        for month in range(1, 13):
            sel = np.array([m == month for m in months])
            month_values = values[sel]
            counts.append(int(month_values.size))
            if month_values.size == 0:
                means.append(global_mean)
                stds.append(global_std)
            elif month_values.size == 1:
                means.append(float(month_values[0]))
                stds.append(global_std)
            else:
                means.append(float(np.mean(month_values)))
                stds.append(float(np.std(month_values)))
        return cls(means=tuple(means), stds=tuple(stds), counts=tuple(counts))

    def mean_for_month(self, month: int) -> float:
        if not 1 <= month <= 12:
            raise ValueError(f"mes fuera de rango [1, 12]: {month}")
        return self.means[month - 1]

    def std_for_month(self, month: int) -> float:
        if not 1 <= month <= 12:
            raise ValueError(f"mes fuera de rango [1, 12]: {month}")
        return self.stds[month - 1]

    def predict_means(self, dates: pd.DatetimeIndex) -> FloatArray:
        return np.array([self.mean_for_month(m) for m in _months(dates)], dtype=np.float64)


def climatology_forecast(climatology: MonthClimatology, target_dates: pd.DatetimeIndex) -> FloatArray:
    """Benchmark de climatología: media mensual de entrenamiento por fecha objetivo."""
    return climatology.predict_means(target_dates)


def persistence_forecast(train_values: FloatArray, n_steps: int) -> FloatArray:
    """Benchmark de persistencia: último valor observado, repetido ``n_steps`` veces."""
    if len(train_values) == 0:
        raise ValueError("persistencia: train_values vacío")
    if n_steps < 1:
        raise ValueError(f"persistencia: n_steps debe ser >= 1, recibido {n_steps}")
    return np.full(n_steps, float(train_values[-1]), dtype=np.float64)


def generate_origins(n_obs: int, *, min_train: int, max_horizon: int, step: int = 1) -> Iterator[int]:
    """Genera orígenes walk-forward válidos.

    Devuelve ``origin`` en ``[min_train, n_obs - max_horizon]`` con paso
    ``step``. Para cada origen, el entrenamiento es ``[:origin]`` (todo
    ``< origin``) y el objetivo más lejano es ``origin + max_horizon - 1``,
    siempre dentro de la serie. Nunca se emite un origen que use datos
    ``>= origin`` para entrenar.
    """
    if n_obs < 1:
        raise ValueError(f"n_obs debe ser >= 1, recibido {n_obs}")
    if min_train < 1:
        raise ValueError(f"min_train debe ser >= 1, recibido {min_train}")
    if max_horizon < 1:
        raise ValueError(f"max_horizon debe ser >= 1, recibido {max_horizon}")
    if step < 1:
        raise ValueError(f"step debe ser >= 1, recibido {step}")
    return iter(range(min_train, n_obs - max_horizon + 1, step))


def temporal_masks(dates: pd.DatetimeIndex, origin_date: pd.Timestamp) -> tuple[BoolArray, BoolArray]:
    """Máscaras ``train`` (``date < origin_date``) y ``eval`` (``date >= origin_date``).

    Split temporal estricto: ningún instante pertenece a ambos conjuntos y
    el entrenamiento precede siempre a la evaluación.
    """
    if len(dates) == 0:
        raise ValueError("temporal_masks: fechas vacías")
    train_mask = np.array([bool(d < origin_date) for d in dates], dtype=np.bool_)
    eval_mask = ~train_mask
    train_mask_typed: BoolArray = train_mask
    eval_mask_typed: BoolArray = eval_mask
    return train_mask_typed, eval_mask_typed


def train_eval_split(values: FloatArray, origin: int) -> tuple[FloatArray, FloatArray]:
    """Parte ``values`` en ``(train=values[:origin], eval=values[origin:])``."""
    if not 1 <= origin < len(values):
        raise ValueError(f"origin fuera de rango [1, {len(values)}): {origin}")
    train: FloatArray = values[:origin]
    eval_values: FloatArray = values[origin:]
    return train, eval_values


def months_of(dates: pd.DatetimeIndex) -> Sequence[int]:
    """Meses (1-12) de cada fecha; helper público para consumidores del módulo."""
    return _months(dates)
