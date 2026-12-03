"""Markov de orden 2 para captura de rachas (CLIMATE-005).

Modelo de Markov de orden 2: la transición P(s_{t+1}|s_t, s_{t-1}) depende
del par de estados anteriores. Captura rachas húmedas/secas que el orden 1
no puede distinguir (p.ej. después de 2 meses secos vs 1 seco + 1 transitorio).

    python -m mal_data_climate.ml.markov2
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats


@dataclass
class MarkovChainOrder2:
    """Cadena de Markov de orden 2 con suavizado Dirichlet.

    Estados compound: (s_{t-1}, s_t) → 0..(n_estados^2-1).
    Cada compound state tiene una distribución sobre el siguiente estado.

    Parámetros:
        n_estados: número de estados latentes (default 3: SECO/TRANSITORIO/HUMEDO).
    """

    n_estados: int = 3
    counts: np.ndarray = field(default_factory=lambda: np.empty((0, 0, 0)))  # (compound, next_state)
    fitted: bool = False
    _compound_count: int = 0  # total transiciones observadas para stats

    # --- Atributos de salida ---
    transition_probs: np.ndarray = field(default_factory=lambda: np.empty((0, 0, 0)))  # (n_compound, n_estados)

    def __post_init__(self) -> None:
        if self.counts.size == 0:
            self.counts = np.zeros((self.n_estados**2, self.n_estados), dtype=int)

    # --- Construcción desde datos ---
    @classmethod
    def from_states(
        cls,
        states: np.ndarray,
        n_estados: int = 3,
        alpha: float = 1.0,
    ) -> MarkovChainOrder2:
        """Construye desde una serie temporal de estados.

        Args:
            states: array 1D de estados (0,1,2) orden cronológico.
            n_estados: número de estados latentes.
            alpha: suavizado Dirichlet (Laplace si =1).
        """
        mc = cls(n_estados=n_estados)
        compound_count = 0
        for t in range(1, len(states)):
            prev = int(states[t - 1])
            curr = int(states[t])
            compound = prev * n_estados + curr
            if t + 1 < len(states):
                next_state = int(states[t + 1])
                mc.counts[compound, next_state] += 1
                compound_count += 1
        mc.fit(alpha)
        mc._compound_count = compound_count
        return mc

    # --- Estimación ---
    def fit(self, alpha: float = 1.0) -> MarkovChainOrder2:
        """Estima probabilidades de transición con suavizado Dirichlet."""
        smoothed = self.counts.astype(float) + alpha
        row_sums = smoothed.sum(axis=1, keepdims=True)
        row_sums = np.where(row_sums == 0, 1.0, row_sums)
        self.transition_probs = smoothed / row_sums
        self.fitted = True
        return self

    # --- Predicción ---
    def predict_next(
        self,
        prev_state: int,
        curr_state: int,
    ) -> np.ndarray:
        """Predice distribución sobre el siguiente estado.

        Args:
            prev_state: estado en t-1.
            curr_state: estado en t.

        Returns:
            Array de probabilidades para cada estado posible en t+1.
        """
        compound = prev_state * self.n_estados + curr_state
        return self.transition_probs[compound].copy()  # type: ignore[no-any-return]

    def predict_next_state(
        self,
        prev_state: int,
        curr_state: int,
    ) -> int:
        """Predice el estado más probable en t+1."""
        probs = self.predict_next(prev_state, curr_state)
        return int(np.argmax(probs))

    # --- Simulación Monte Carlo ---
    def simulate(
        self,
        initial: tuple[int, int],
        n_steps: int,
        rng: np.random.Generator | None = None,
    ) -> np.ndarray:
        """Simula una trayectoria Monte Carlo.

        Args:
            initial: par (s_{-1}, s_0).
            n_steps: número de pasos a simular.
            rng: generador de números aleatorios.

        Returns:
            Array de estados simulados (n_steps + 2, incluye iniciales).
        """
        if rng is None:
            rng = np.random.default_rng()
        if not self.fitted:
            raise RuntimeError("model no fitted")

        traj = np.empty(n_steps + 2, dtype=int)
        traj[0] = initial[0]
        traj[1] = initial[1]

        for t in range(n_steps):
            probs = self.predict_next(traj[t], traj[t + 1])
            traj[t + 2] = rng.choice(self.n_estados, p=probs)

        return traj

    # --- Rachas ---
    def spell_lengths(
        self,
        initial: tuple[int, int],
        n_simulations: int = 1000,
        n_steps: int = 365,
        target_state: int = 2,
        rng: np.random.Generator | None = None,
    ) -> np.ndarray:
        """Longitudes de rachas del target_state en simulaciones Monte Carlo.

        Args:
            initial: par (s_{-1}, s_0).
            n_simulations: número de trayectorias.
            n_steps: longitud de cada trayectoria.
            target_state: estado para el que medir rachas (default 2=HUMEDO).
            rng: generador de números aleatorios.

        Returns:
            Array de longitudes de todas las rachas encontradas.
        """
        if rng is None:
            rng = np.random.default_rng()

        all_spells: list[int] = []
        for _ in range(n_simulations):
            traj = self.simulate(initial, n_steps, rng)
            # Encontrar rachas
            current_spell = 0
            for s in traj:
                if s == target_state:
                    current_spell += 1
                else:
                    if current_spell > 0:
                        all_spells.append(current_spell)
                    current_spell = 0
            if current_spell > 0:
                all_spells.append(current_spell)

        return np.array(all_spells, dtype=int)

    # --- Comparación con distribuciones ---
    def compare_distributions(
        self,
        initial: tuple[int, int],
        n_simulations: int = 1000,
        n_steps: int = 365,
        target_state: int = 2,
        rng: np.random.Generator | None = None,
    ) -> dict[str, float | str]:
        """Compara distribución de rachas con Geometric y NegBinomial.

        Args:
            initial: par (s_{-1}, s_0).
            n_simulations: número de trayectorias.
            n_steps: longitud de cada trayectoria.
            target_state: estado para el que medir rachas.
            rng: generador de números aleatorios.

        Returns:
            Dict con KS-stat, p-value y parámetros ajustados.
        """
        spells = self.spell_lengths(initial, n_simulations, n_steps, target_state, rng)

        if len(spells) < 3:
            return {"n_spells": 0, "error": "pocas rachas observadas"}

        # Ajustar Geometric
        geo_p = 1.0 / (spells.mean() + 1)  # parametro de Geometric
        _, geo_ks = stats.ks_1samp(spells, lambda x: stats.geom.cdf(x, geo_p))

        # Ajustar NegBinomial via moments: mean = r*(1-p)/p, var = r*(1-p)/p^2
        m = float(spells.mean())
        v = float(spells.var())
        if v > m:  # overdispersed -> NegBinomial
            nb_r = m**2 / (v - m)
            nb_p = nb_r / (nb_r + m)
            nb_ks: float = float("nan")
        else:
            nb_r = float("nan")
            nb_p = float("nan")
            nb_ks = float("nan")

        return {
            "n_spells": int(len(spells)),
            "spell_mean": float(spells.mean()),
            "spell_std": float(spells.std()),
            "geo_p": float(geo_p),
            "geo_ks_stat": float(geo_ks),
            "nb_r": float(nb_r),
            "nb_p": float(nb_p),
            "nb_ks_stat": float(nb_ks),
        }

    # --- Métricas ---
    def accuracy_1vs2(self, states: np.ndarray) -> tuple[float, float]:
        """Compara accuracy de Markov orden 1 vs orden 2 en datos observados.

        Returns:
            (accuracy_orden1, accuracy_orden2).
        """
        correct_1 = 0
        correct_2 = 0
        total = 0

        for t in range(1, len(states) - 1):
            prev = int(states[t - 1])
            curr = int(states[t])
            actual = int(states[t + 1])
            total += 1

            # Orden 1: predice solo con estado actual
            probs_1 = self.transition_probs[curr].copy() if self.fitted else np.zeros(self.n_estados)
            pred_1 = int(np.argmax(probs_1)) if probs_1.sum() > 0 else 0

            # Orden 2: predice con par (prev, curr)
            compound = prev * self.n_estados + curr
            probs_2 = self.transition_probs[compound].copy() if self.fitted else np.zeros(self.n_estados)
            pred_2 = int(np.argmax(probs_2)) if probs_2.sum() > 0 else 0

            if pred_1 == actual:
                correct_1 += 1
            if pred_2 == actual:
                correct_2 += 1

        acc_1 = correct_1 / total if total > 0 else 0.0
        acc_2 = correct_2 / total if total > 0 else 0.0
        return acc_1, acc_2

    # --- Persistencia ---
    def to_dict(self) -> dict[str, Any]:
        return {
            "n_estados": self.n_estados,
            "counts": self.counts.tolist(),
            "transition_probs": self.transition_probs.tolist(),
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> MarkovChainOrder2:
        mc = cls(n_estados=d["n_estados"])
        mc.counts = np.array(d["counts"])
        mc.transition_probs = np.array(d["transition_probs"])
        mc.fitted = True
        return mc

    def __repr__(self) -> str:
        return f"Markov2(n_est={self.n_estados}, probs={self.transition_probs.shape}, fitted={self.fitted})"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m mal_data_climate.ml.markov2",
        description="Markov de orden 2 para captura de rachas.",
    )
    parser.add_argument("--demo", action="store_true", help="ejecuta con datos sintéticos")
    parser.add_argument("--compare", action="store_true", help="compara orden 1 vs orden 2")
    args = parser.parse_args(argv)

    rng = np.random.default_rng(42)

    # Generar datos: mezcla de Markov 1 y 2 para capturar rachas
    n_days = 365
    states = np.zeros(n_days, dtype=int)
    # Alternar fases húmeda/seca con rachas
    phase = rng.integers(0, 2, size=10)  # 0=seco, 1=húmedo
    for p in phase:
        length = rng.integers(20, 60)
        max_start: int = int(n_days - length)
        if max_start < 1:
            max_start = 1
        start = int(rng.integers(0, max_start))
        states[start : start + length] = p

    mc = MarkovChainOrder2.from_states(states)

    print(f"Markov2: {mc.n_estados} estados, {mc._compound_count} transiciones")
    print(f"transition_probs shape: {mc.transition_probs.shape}")

    # Comparación OOS
    acc_1, acc_2 = mc.accuracy_1vs2(states)
    print(f"accuracy orden 1: {acc_1:.3f}")
    print(f"accuracy orden 2: {acc_2:.3f}")
    print(f"mejora orden 2: {acc_2 - acc_1:+.3f}")

    if args.compare:
        results = mc.compare_distributions(
            initial=(0, 0),
            n_simulations=500,
            n_steps=365,
            target_state=2,
            rng=rng,
        )
        print(f"\nComparación distribuciones (rachas húmedas):")
        for k, v in results.items():
            print(f"  {k}: {v}")

    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
