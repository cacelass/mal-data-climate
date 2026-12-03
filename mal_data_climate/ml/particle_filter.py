"""Filtro de partículas para pronóstico mensual auto-correctivo (CLIMATE-008).

Mantiene un ensemble de miembros MC completos y los re-pesaa mensualmente
con observaciones CHIRPS. Los primeros 12-18 meses se corrigen con
observación real para reducir el drift del modelo.

    python -m mal_data_climate.ml.particle_filter
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from scipy.stats import norm


@dataclass
class ParticleFilter:
    """Filtro de partículas con re-weighting mensual y resampling.

    Cada miembro es una trayectoria completa de estados latentes
    (SECO/TRANSITORIO/HUMEDO) generada por simulación Monte Carlo.

    Parámetros:
        n_particles: número de miembros del ensemble.
        n_steps: número de pasos a simular.
        n_states: número de estados latentes (default 3).
        resample_threshold: umbral efectivo para resampling (N_eff).
    """

    n_particles: int = 100
    n_steps: int = 365
    n_states: int = 3
    resample_threshold: float = 0.5

    # --- Atributos ---
    particles: np.ndarray = field(default_factory=lambda: np.empty((0, 0)))
    weights: np.ndarray = field(default_factory=lambda: np.ones(100) / 100)
    n_eff: float = 0.0

    def simulate_initial(
        self,
        transition_fn: Any,
        initial_fn: Any,
        rng: np.random.Generator | None = None,
    ) -> ParticleFilter:
        if rng is None:
            rng = np.random.default_rng()

        self.particles = np.zeros((self.n_particles, self.n_steps), dtype=int)

        for i in range(self.n_particles):
            self.particles[i, 0] = initial_fn(i)

        for t in range(self.n_steps - 1):
            for i in range(self.n_particles):
                self.particles[i, t + 1] = transition_fn(i, t, self.particles[i, t])

        self.weights = np.ones(self.n_particles) / self.n_particles
        return self

    def update_weights(
        self,
        observations: np.ndarray,
        emission_fn: Any,
        step: int | None = None,
    ) -> ParticleFilter:
        if step is None:
            step = self.n_steps - 1

        log_weights = np.log(self.weights + 1e-300)
        for i in range(self.n_particles):
            state = int(self.particles[i, step])
            log_weights[i] += emission_fn(i, step, state)

        max_log_w = log_weights.max()
        log_weights -= max_log_w
        weights = np.exp(log_weights)
        w_sum = weights.sum()
        if w_sum > 0:
            self.weights = weights / w_sum
        else:
            self.weights = np.ones(self.n_particles) / self.n_particles

        w_sq = self.weights**2
        self.n_eff = 1.0 / w_sq.sum()
        return self

    def resample(self, rng: np.random.Generator | None = None) -> ParticleFilter:
        if self.n_eff < self.resample_threshold * self.n_particles:
            if rng is None:
                rng = np.random.default_rng()
            indices = rng.choice(
                self.n_particles,
                size=self.n_particles,
                p=self.weights,
            )
            self.particles = self.particles[indices].copy()
            self.weights = np.ones(self.n_particles) / self.n_particles
            self.n_eff = float(self.n_particles)
        return self

    def predict_pdf(self, step: int | None = None) -> dict[str, Any]:
        if step is None:
            step = self.n_steps - 1

        pdf = np.zeros(self.n_states)
        for k in range(self.n_states):
            mask = self.particles[:, step] == k
            pdf[k] = self.weights[mask].sum()

        return {
            "step": step,
            "pdf": pdf,
            "states": np.arange(self.n_states),
            "n_eff": self.n_eff,
        }

    def correct_with_observation(
        self,
        observed_state: int,
        step: int,
        likelihood_fn: Any | None = None,
    ) -> ParticleFilter:
        if likelihood_fn is None:

            def likelihood_fn(s: int) -> float:
                return 1.0 if s == observed_state else 0.1

        for i in range(self.n_particles):
            state = int(self.particles[i, step])
            w_mult = likelihood_fn(state)
            self.weights[i] *= w_mult

        w_sum = self.weights.sum()
        if w_sum > 0:
            self.weights /= w_sum
        else:
            self.weights = np.ones(self.n_particles) / self.n_particles

        self.n_eff = 1.0 / (self.weights**2).sum()
        return self

    def accuracy(self, true_states: np.ndarray, step_start: int = 0) -> float:
        true = int(true_states[step_start])
        correct = np.zeros(self.n_particles)
        for i in range(self.n_particles):
            correct[i] = 1.0 if int(self.particles[i, step_start]) == true else 0.0
        return float(np.dot(self.weights, correct))

    def to_dict(self) -> dict[str, Any]:
        return {
            "n_particles": self.n_particles,
            "n_steps": self.n_steps,
            "n_states": self.n_states,
            "particles": self.particles.tolist(),
            "weights": self.weights.tolist(),
            "n_eff": self.n_eff,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ParticleFilter:
        pf = cls(
            n_particles=d["n_particles"],
            n_steps=d["n_steps"],
            n_states=d["n_states"],
        )
        pf.particles = np.array(d["particles"])
        pf.weights = np.array(d["weights"])
        pf.n_eff = d.get("n_eff", 0.0)
        return pf

    def __repr__(self) -> str:
        return f"ParticleFilter(n={self.n_particles}, steps={self.n_steps}, n_eff={self.n_eff:.1f})"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m mal_data_climate.ml.particle_filter",
        description="Filtro de partículas para pronóstico mensual.",
    )
    parser.add_argument("--demo", action="store_true", help="ejecuta con datos sintéticos")
    args = parser.parse_args(argv)

    if args.demo:
        rng = np.random.default_rng(42)
        n = 365
        K = 3

        true_states = np.zeros(n, dtype=int)
        pos = 0
        while pos < n:
            state = rng.integers(0, K)
            length = rng.integers(30, 80)
            end = min(int(pos + length), n)
            true_states[pos:end] = state
            pos = end

        observations = rng.normal(0, 1, n)

        def initial_fn(particle_idx: int) -> int:
            return int(true_states[0])

        def transition_fn(particle_idx: int, t: int, prev_state: int) -> int:
            if rng.random() < 0.85:
                return prev_state
            return int(rng.integers(0, K))

        def emission_fn(particle_idx: int, t: int, state: int) -> float:
            mu = [0.0, 1.5, 3.0]
            sigma = 1.0
            return float(norm.logpdf(observations[t], mu[state], sigma))

        pf = ParticleFilter(n_particles=50, n_steps=n, n_states=K)
        pf.simulate_initial(transition_fn, initial_fn, rng)

        monthly_steps = list(range(30, n, 30))
        for step in monthly_steps:
            pf.update_weights(observations, emission_fn, step)
            pf.resample(rng)

        pdf = pf.predict_pdf()
        pdf_arr: np.ndarray = pdf["pdf"]
        print(f"ParticleFilter: {pf.n_particles} partículas, {pf.n_steps} pasos")
        print(f"N_eff final: {pf.n_eff:.1f}")
        print(f"PDF final: {np.round(pdf_arr, 3)}")
        print(f"Accuracy (t=0): {pf.accuracy(true_states, 0):.3f}")

        crude_pdf = np.zeros(K)
        for k in range(K):
            mask = pf.particles[:, -1] == k
            crude_pdf[k] = mask.sum() / pf.n_particles
        print(f"PDF crude: {np.round(crude_pdf, 3)}")

        return 0
    else:
        print("uso: --demo para datos sintéticos")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
