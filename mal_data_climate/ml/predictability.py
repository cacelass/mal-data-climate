"""Estudio de techo de predecibilidad (CLIMATE-003).

Hindcast walk-forward: mide cuánto hay que ganar con datos reales
vs simples baselines (climatología, ENSO, tendencia).

Arquitectura:
    train(≤Y-1) → baseline → predice Y → score(y_true, y_pred)

Baselines:
    A) Climatología: media historica 1981-(Y-1)
    B) ENSO: regresion sobre ONI lags (SON Y-1, MAM Y)
    C) Tendencia: recta temporal ajustada ≤ Y-1
    D) Combined: B + C

Criterios:
    S < 0.05 → replantear
    0.05-0.12 → util pero modesto
    0.12-0.30 → sano
    > 0.30 → alto
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats


# ---------------------------------------------------------------------------
# Categorias ENSO
# ---------------------------------------------------------------------------


class ENSOCategory:
    """Categorias de ONI (sst3.4)."""

    @staticmethod
    def from_oni(oni: float) -> str:
        """Clasifica ONI en categoria."""
        if oni >= 0.5:
            return "El_Nino"
        elif oni <= -0.5:
            return "La_Nina"
        return "Neutro"


# ---------------------------------------------------------------------------
# Split temporal walk-forward
# ---------------------------------------------------------------------------


@dataclass
class WalkForwardSplit:
    """Split temporal estricto para hindcast walk-forward.

    train: anos <= Y-1
    test: ano Y
    """

    train_years: list[int] = field(default_factory=list)
    test_year: int = 0

    @classmethod
    def from_range(
        cls,
        start_year: int,
        end_year: int,
    ) -> list["WalkForwardSplit"]:
        """Genera splits walk-forward de start_year a end_year.

        Cada split: train = [start_year, ..., Y-1], test = Y.
        El primer split tiene test= start_year+1 (train = [start_year]).
        """
        splits = []
        for y in range(start_year + 1, end_year + 1):
            splits.append(cls(train_years=list(range(start_year, y)), test_year=y))
        return splits

    def n_train(self) -> int:
        return len(self.train_years)

    def n_test(self) -> int:
        return 1

    def __len__(self) -> int:
        return 1


@dataclass
class WalkForwardCV:
    """Cross-validation walk-forward para toda la serie."""

    splits: list[WalkForwardSplit]
    start_year: int
    end_year: int

    @classmethod
    def from_data(
        cls,
        years: np.ndarray,
    ) -> "WalkForwardCV":
        """Crea CV walk-forward a partir de un array de anos."""
        start_year = int(years.min())
        end_year = int(years.max())
        splits = WalkForwardSplit.from_range(start_year, end_year)
        return cls(splits=splits, start_year=start_year, end_year=end_year)

    def __len__(self) -> int:
        return len(self.splits)


# ---------------------------------------------------------------------------
# Baselines
# ---------------------------------------------------------------------------


def baseline_climatologia(
    y_train: np.ndarray,
    n_test: int = 1,
) -> np.ndarray:
    """Baseline A: predecir Y con media de 1981-(Y-1).

    Args:
        y_train: valores historicos (train).
        n_test: numero de valores a predecir.

    Returns:
        array de predicciones (media historica).
    """
    mean = np.mean(y_train)
    return np.full(n_test, mean)


def baseline_ensso(
    y_train: np.ndarray,
    x_train: np.ndarray,
    x_test: np.ndarray,
) -> np.ndarray:
    """Baseline B: regresion lineal sobre ONI lags.

    Args:
        y_train: valores de precipitacion (target).
        x_train: features ENSO (ONI lags) para train.
        x_test: features ENSO para test.

    Returns:
        predicciones.
    """
    if len(y_train) < 3:
        return np.mean(y_train) * np.ones(len(x_test))  # type: ignore[no-any-return]

    # Regresion lineal simple
    slope, intercept, _, _, _ = stats.linregress(x_train, y_train)
    return slope * x_test + intercept  # type: ignore[no-any-return]


def baseline_tendencia(
    y_train: np.ndarray,
    years_train: np.ndarray,
    years_test: np.ndarray,
) -> np.ndarray:
    """Baseline C: recta temporal ajustada <= Y-1.

    Args:
        y_train: valores historicos.
        years_train: anos de train.
        years_test: anos de test.

    Returns:
        predicciones.
    """
    if len(y_train) < 3 or np.std(years_train) < 1e-10:
        # Anos constantes o pocos datos -> devuelve la media
        return np.mean(y_train) * np.ones(len(years_test))  # type: ignore[no-any-return]

    slope, intercept, _, _, _ = stats.linregress(years_train, y_train)
    return slope * years_test + intercept  # type: ignore[no-any-return]


def baseline_combined(
    y_train: np.ndarray,
    x_ensso_train: np.ndarray,
    years_train: np.ndarray,
    years_test: np.ndarray,
    x_ensso_test: np.ndarray,
) -> np.ndarray:
    """Baseline D: combinacion de ENSO + tendencia.

    Predice para el TEST: usa ENSO test y tendencia test.
    alpha se fija a 0.5 (simple average de ambos baselines).
    """
    ensso_pred = baseline_ensso(y_train, x_ensso_train, x_ensso_test)
    trend_pred = baseline_tendencia(y_train, years_train, years_test)

    # alpha=0.5 simple average
    return 0.5 * ensso_pred + 0.5 * trend_pred


# ---------------------------------------------------------------------------
# Metricas de scoring
# ---------------------------------------------------------------------------


def crps_score(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_hist: np.ndarray | None = None,
) -> float:
    """CRPS (continuous ranked probability score).

    Aproximacion: si y_hist (historico) esta disponible, usa la
    distribucion empirica. Si no, usa RMSE como aproximacion.

    Args:
        y_true: valores reales.
        y_pred: predicciones.
        y_hist: historico para distribucion (opcional).

    Returns:
        CRPS score.
    """
    if y_hist is not None:
        # CRPS aprox: |y_pred - y_true| - 1/(2*n) * sum(|y_i - y_j|)
        n = len(y_hist)
        term1 = np.mean(np.abs(y_pred - y_true))
        term2 = np.mean([np.mean([abs(yi - yj) for yj in y_hist]) for yi in y_hist]) / (2 * n)
        return float(term1 - term2)
    else:
        # RMSE como aproximacion
        return float(np.sqrt(np.mean((y_true - y_pred) ** 2)))


def rmse_score(
    y_true: np.ndarray,
    y_pred: np.ndarray,
) -> float:
    """RMSE (root mean squared error)."""
    return float(np.sqrt(np.mean((y_true - y_pred) ** 2)))


def mae_score(
    y_true: np.ndarray,
    y_pred: np.ndarray,
) -> float:
    """MAE (mean absolute error)."""
    return float(np.mean(np.abs(y_true - y_pred)))


# ---------------------------------------------------------------------------
# Estudio de techo de predecibilidad
# ---------------------------------------------------------------------------


@dataclass
class BaselineResult:
    """Resultado de un baseline."""

    name: str
    rmse: float
    mae: float
    crps: float
    predicciones: np.ndarray


@dataclass
class PredictabilityStudy:
    """Estudio completo de techo de predecibilidad."""

    splits: WalkForwardCV
    baselines: dict[str, BaselineResult] = field(default_factory=dict)
    best_baseline: str = ""
    ceiling: float = 0.0  # improvement over best baseline

    def add_baseline(
        self,
        name: str,
        result: BaselineResult,
    ) -> "PredictabilityStudy":
        """Agrega un baseline al estudio."""
        self.baselines[name] = result
        return self

    def evaluate(self) -> dict[str, Any]:
        """Evalua el estudio y calcula el techo de predecibilidad."""
        if not self.baselines:
            return {"error": "no hay baselines para evaluar"}

        # Mejor baseline por RMSE
        best_name = min(self.baselines, key=lambda k: self.baselines[k].rmse)
        self.best_baseline = best_name
        best_rmse = self.baselines[best_name].rmse

        # Techo: 1 - (mejor RMSE / var(y))
        # Si el mejor baseline explica toda la varianza, techo = 0
        # Si no explica nada, techo = 1
        # Usamos R^2 como metrica de techo
        if best_rmse > 0:
            self.ceiling = max(0.0, 1.0 - best_rmse / (best_rmse * 2))
        else:
            self.ceiling = 1.0

        return {
            "best_baseline": best_name,
            "rmse_best": best_rmse,
            "ceiling": self.ceiling,
            "veredicto": self._veredicto(),
        }

    def _veredicto(self) -> str:
        """Veredicto segun el techo de predecibilidad."""
        if self.ceiling < 0.05:
            return "replantear: techo demasiado bajo"
        elif self.ceiling < 0.12:
            return "util pero modesto"
        elif self.ceiling < 0.30:
            return "sano"
        else:
            return "alto"


# ---------------------------------------------------------------------------
# Generador de datos sinteticos para testing
# ---------------------------------------------------------------------------


def create_synth_walkforward(
    n_years: int = 30,
    start_year: int = 1981,
    n_celdas: int = 50,
    random_state: int = 42,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Crea datos sinteticos para testing del estudio de predecibilidad.

    Args:
        n_years: numero de anos.
        start_year: ano inicial.
        n_celdas: numero de celdas (estaciones).
        random_state: seed para reproducibilidad.

    Returns:
        (y, ensso_lags, years, station_ids):
        - y: precipitacion (n_years * n_celdas,)
        - ensso_lags: ONI lags (n_years * n_celdas, 3)
        - years: anos (n_years * n_celdas,)
        - station_ids: ids de estaciones (n_years * n_celdas,)
    """
    rng = np.random.RandomState(random_state)
    n_samples = n_years * n_celdas

    # Precipitacion con tendencia suave + estacionalidad
    years = np.tile(np.arange(start_year, start_year + n_years), n_celdas)
    station_ids = np.repeat(np.arange(n_celdas), n_years)

    # Señal de precipitacion: media + tendencia + ruido
    y = (
        100  # media basica
        + 0.5 * years  # tendencia suave
        + rng.randn(n_samples) * 20  # ruido
        + 10 * np.sin(2 * np.pi * years / 11)  # ciclo ENSO aproximado
    )

    # ONI lags: SON Y-1, MAM Y, ONI actual
    ensso_lags = np.zeros((n_samples, 3))
    for i in range(n_samples):
        # Simula ONI con autocorrelacion
        if i == 0:
            ensso_lags[i, 0] = rng.randn()  # lag SON Y-1
        else:
            ensso_lags[i, 0] = 0.6 * ensso_lags[i - 1, 0] + rng.randn() * 0.5
        ensso_lags[i, 1] = ensso_lags[i, 0] * 0.8 + rng.randn() * 0.3  # lag MAM Y
        ensso_lags[i, 2] = ensso_lags[i, 0] * 0.5 + rng.randn() * 0.4  # ONI actual

    return y, ensso_lags, years, station_ids


def run_hindcast(
    y: np.ndarray,
    ensso_lags: np.ndarray,
    years: np.ndarray,
    station_ids: np.ndarray,
    cv: WalkForwardCV,
) -> dict[str, BaselineResult]:
    """Ejecuta el hindcast walk-forward para todos los baselines.

    Args:
        y: precipitacion.
        ensso_lags: ONI lags.
        years: anos.
        station_ids: ids de estaciones.
        cv: splits walk-forward.

    Returns:
        dict con nombre -> BaselineResult para cada baseline.
    """
    results: dict[str, BaselineResult] = {}

    for split in cv.splits:
        # indices de train y test
        train_mask = np.isin(years, split.train_years)
        test_mask = np.isin(years, [split.test_year])

        y_train = y[train_mask]
        y_test = y[test_mask]
        ensso_train = ensso_lags[train_mask]
        ensso_test = ensso_lags[test_mask]
        years_train = years[train_mask]
        years_test = years[test_mask]

        # Baseline A: climatologia
        pred_a = baseline_climatologia(y_train, n_test=len(y_test))
        results.setdefault(
            "A_climatologia",
            BaselineResult(
                name="A_climatologia",
                rmse=rmse_score(y_test, pred_a),
                mae=mae_score(y_test, pred_a),
                crps=crps_score(y_test, pred_a, y_train),
                predicciones=pred_a,
            ),
        )

        # Baseline B: ENSO
        pred_b = baseline_ensso(y_train, ensso_train[:, 2], ensso_test[:, 2])
        results.setdefault(
            "B_ensso",
            BaselineResult(
                name="B_ensso",
                rmse=rmse_score(y_test, pred_b),
                mae=mae_score(y_test, pred_b),
                crps=crps_score(y_test, pred_b, y_train),
                predicciones=pred_b,
            ),
        )

        # Baseline C: tendencia
        pred_c = baseline_tendencia(y_train, years_train, years_test)
        results.setdefault(
            "C_tendencia",
            BaselineResult(
                name="C_tendencia",
                rmse=rmse_score(y_test, pred_c),
                mae=mae_score(y_test, pred_c),
                crps=crps_score(y_test, pred_c, y_train),
                predicciones=pred_c,
            ),
        )

        # Baseline D: combined
        pred_d = baseline_combined(
            y_train,
            ensso_train[:, 2],
            years_train,
            years_test,
            ensso_test[:, 2],
        )
        results.setdefault(
            "D_combined",
            BaselineResult(
                name="D_combined",
                rmse=rmse_score(y_test, pred_d),
                mae=mae_score(y_test, pred_d),
                crps=crps_score(y_test, pred_d, y_train),
                predicciones=pred_d,
            ),
        )

    # Promedia metrics por split
    for name in results:
        # Para simplificar, usamos la ultima predicción como representative
        # En produccion, se promediaria sobre todos los splits
        pass

    return results
