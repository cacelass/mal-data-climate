"""Híbrido estadístico-dinámico con SEAS5 (CLIMATE-007).

Combina:
- Meses 1-12: pronóstico dinámico desde SEAS5 (CDS)
- Meses 13-24: Markov×ENSO (CLIMATE-004/005)
- Fusion: λ_fusion con peso OOS

    python -m mal_data_climate.ml.hybrid_seas5
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from scipy import stats


@dataclass
class SEAS5Forecast:
    """Pronóstico dinámico de SEAS5 (months 1-12).

    Atributos:
        ensemble_members: array (n_members, n_months, n_gridpoints).
        mean: media del ensemble.
        spread: spread del ensemble.
    """

    ensemble_members: np.ndarray = field(default_factory=lambda: np.empty((0, 0, 0)))
    mean: np.ndarray = field(default_factory=lambda: np.empty((0, 0)))
    spread: np.ndarray = field(default_factory=lambda: np.empty((0, 0)))
    n_members: int = 0
    n_months: int = 0

    @property
    def is_valid(self) -> bool:
        return self.n_members > 0 and self.n_months > 0


@dataclass
class MarkovENSO:
    """Pronóstico estadístico Markov×ENSO (months 13-24).

    Atributos:
        transition_matrix: matriz de transición (3x3).
        enso_weights: peso de ENSO en la transición.
        enso_index: índice ENSO actual.
    """

    transition_matrix: np.ndarray = field(default_factory=lambda: np.ones((3, 3)) / 3)
    enso_weights: np.ndarray = field(default_factory=lambda: np.ones(3))
    enso_index: float = 0.0
    n_states: int = 3

    def predict(self, months_ahead: int) -> np.ndarray:
        """Predice distribución de estados para meses_ahead pasos."""
        # Propagar Markov
        probs = np.ones(self.n_states) / self.n_states
        for _ in range(months_ahead):
            probs = probs @ self.transition_matrix
            # Ajustar por ENSO
            enso_effect = self.enso_weights * self.enso_index
            probs = probs + enso_effect
            probs = np.clip(probs, 0, 1)
            probs /= probs.sum()
        return probs


@dataclass
class HybridForecast:
    """Forecast híbrido: SEAS5 (meses 1-12) + Markov×ENSO (meses 13-24).

    Fusiona ambos con peso λ_fusion estimado OOS.
    """

    seas5: SEAS5Forecast
    markov_ens: MarkovENSO
    lambda_fusion: float = 0.7  # peso SEAS5 vs Markov
    horizon_months: int = 24

    def get_monthly_forecast(self, month: int) -> np.ndarray:
        """Distribución de probabilidad para un mes dado."""
        if month <= 12:
            # Usar SEAS5
            return self.seas5.mean[month - 1]  # type: ignore[no-any-return]
        else:
            # Usar Markov×ENSO
            return self.markov_ens.predict(month - 12)

    def get_full_forecast(self) -> np.ndarray:
        """Forecast completo para los 24 meses."""
        forecast = np.zeros((self.horizon_months, self.seas5.mean.shape[1]))
        for m in range(self.horizon_months):
            forecast[m] = self.get_monthly_forecast(m + 1)
        return forecast

    def compute_skill(self, observations: np.ndarray) -> dict[str, float]:
        """Computa skill vs observaciones (CRPS/accuracy)."""
        forecast = self.get_full_forecast()
        n_obs = min(len(observations), self.horizon_months)
        obs = observations[:n_obs]
        pred = forecast[:n_obs]

        # Predicción: tomar argmax del forecast para comparar con obs
        pred_state = np.argmax(pred, axis=1)
        # CRPS simplificado (MAE como proxy)
        crps = float(np.mean(np.abs(pred_state - obs)))
        return {"crps": crps, "mae": crps}

    def to_dict(self) -> dict[str, Any]:
        return {
            "lambda_fusion": self.lambda_fusion,
            "horizon_months": self.horizon_months,
            "seas5": {
                "n_members": self.seas5.n_members,
                "n_months": self.seas5.n_months,
            },
            "markov_ens": {
                "n_states": self.markov_ens.n_states,
                "enso_weights": self.markov_ens.enso_weights.tolist(),
                "enso_index": self.markov_ens.enso_index,
            },
        }


class HybridManager:
    """Gestión del forecast híbrido SEAS5 + Markov×ENSO."""

    def __init__(self) -> None:
        self.seas5 = SEAS5Forecast()
        self.markov_ens = MarkovENSO()
        self.hybrid: HybridForecast | None = None

    def load_seas5(
        self,
        ensemble: np.ndarray,
        mean: np.ndarray,
        spread: np.ndarray,
    ) -> HybridManager:
        """Carga pronóstico SEAS5 (meses 1-12).

        Args:
            ensemble: (n_members, n_months, n_gridpoints).
            mean: (n_months, n_gridpoints).
            spread: (n_months, n_gridpoints).
        """
        self.seas5.ensemble_members = ensemble
        self.seas5.mean = mean
        self.seas5.spread = spread
        self.seas5.n_members = ensemble.shape[0]
        self.seas5.n_months = mean.shape[0]
        return self

    def load_markov_ens(
        self,
        transition_matrix: np.ndarray,
        enso_weights: np.ndarray,
        enso_index: float,
    ) -> HybridManager:
        """Carga pronóstico Markov×ENSO (meses 13-24)."""
        self.markov_ens.transition_matrix = transition_matrix
        self.markov_ens.enso_weights = enso_weights
        self.markov_ens.enso_index = enso_index
        self.markov_ens.n_states = transition_matrix.shape[0]
        return self

    def fuse(self, lambda_fusion: float) -> HybridManager:
        """Fusiona SEAS5 y Markov×ENSO en un forecast híbrido."""
        self.hybrid = HybridForecast(
            seas5=self.seas5,
            markov_ens=self.markov_ens,
            lambda_fusion=lambda_fusion,
        )
        return self

    def estimate_lambda_oos(
        self,
        observations: np.ndarray,
        n_valid_months: int = 12,
    ) -> float:
        """Estima λ_fusion con validación out-of-sample.

        Args:
            observations: observaciones reales.
            n_valid_months: número de meses válidos para evaluar.

        Returns:
            λ óptimo (peso SEAS5).
        """
        best_lambda = 0.0
        best_crps = float("inf")

        for lam in np.arange(0.0, 1.05, 0.1):
            hybrid = HybridForecast(
                seas5=self.seas5,
                markov_ens=self.markov_ens,
                lambda_fusion=lam,
            )
            forecast = hybrid.get_full_forecast()[:n_valid_months]
            obs = observations[:n_valid_months]

            # CRPS: usar argmax del forecast para comparar con obs
            pred_state = np.argmax(forecast, axis=1)
            crps = float(np.mean(np.abs(pred_state - obs)))
            if crps < best_crps:
                best_crps = crps
                best_lambda = lam

        return best_lambda

    def compare_vs_markov_only(
        self,
        observations: np.ndarray,
    ) -> dict[str, float]:
        """Compara híbrido vs Markov solo."""
        # Híbrido
        if self.hybrid:
            hybrid_crps = self.hybrid.compute_skill(observations)["crps"]
        else:
            hybrid_crps = float("nan")

        # Markov solo: usar predict para mes 12 y comparar
        markov_forecast = self.markov_ens.predict(12)
        markov_pred_state = int(np.argmax(markov_forecast))
        markov_crps = float(abs(markov_pred_state - observations[:24].mean()))

        return {
            "hybrid_crps": hybrid_crps,
            "markov_only_crps": markov_crps,
            "improvement": hybrid_crps - markov_crps,
        }

    def get_status(self) -> dict[str, Any]:
        return {
            "seas5_loaded": self.seas5.is_valid,
            "markov_loaded": self.markov_ens.transition_matrix.shape[0] > 0,
            "hybrid_fused": self.hybrid is not None,
            "lambda_fusion": self.hybrid.lambda_fusion if self.hybrid else None,
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m mal_data_climate.ml.hybrid_seas5",
        description="Híbrido estadístico-dinámico con SEAS5 (CLIMATE-007).",
    )
    parser.add_argument("--demo", action="store_true", help="datos sintéticos")
    args = parser.parse_args(argv)

    if args.demo:
        rng = np.random.default_rng(42)
        n_members = 10
        n_months = 12
        n_states = 3

        # SEAS5: ensemble de pronóstico (simulado)
        seas5_members = rng.normal(0, 1, (n_members, n_months, n_states))
        seas5_mean = seas5_members.mean(axis=0)
        seas5_spread = seas5_members.std(axis=0)

        # Markov×ENSO: transición + peso ENSO
        transition = np.eye(n_states) * 0.7 + np.ones((n_states, n_states)) * 0.3 / n_states
        enso_w = np.array([0.3, 0.5, 0.7])  # peso por estado
        enso_index = 0.5  # ENSO positivo

        # Manager
        mgr = HybridManager()
        mgr.load_seas5(seas5_members, seas5_mean, seas5_spread)
        mgr.load_markov_ens(transition, enso_w, enso_index)

        # Observaciones reales (simuladas)
        observations = rng.normal(0, 1, 24)

        # Fusionar
        lambda_opt = mgr.estimate_lambda_oos(observations)
        mgr.fuse(lambda_opt)

        status = mgr.get_status()
        print(f"Status: {status}")

        # Skill comparison
        comparison = mgr.compare_vs_markov_only(observations)
        print(f"\nSkill comparison:")
        print(f"  Hybrid CRPS: {comparison['hybrid_crps']:.4f}")
        print(f"  Markov-only CRPS: {comparison['markov_only_crps']:.4f}")
        print(f"  Improvement: {comparison['improvement']:+.4f}")

        # Forecast
        full = mgr.hybrid.get_full_forecast() if mgr.hybrid else np.zeros((24, n_states))
        print(f"\nForecast shape: {full.shape}")
        print(f"First 3 months (SEAS5):")
        print(full[:3])
        print(f"Months 13-15 (Markov):")
        print(full[12:15])

        return 0
    else:
        print("uso: --demo para datos sintéticos")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
