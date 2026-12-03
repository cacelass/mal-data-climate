"""Hidden Markov Model para captura de estados latentes (CLIMATE-004).

Modelo No-Homogeneous HMM inspirado en Hughes & Guttorp (1994):
los estados latentes (p.ej. monzón activo/break) generan observaciones
de lluvia. El HMM captura patrones temporales que un Markov de orden 1
o bins observados no pueden distinguir.

    python -m mal_data_climate.ml.hmm
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from scipy.stats import norm


@dataclass
class HMM:
    """Hidden Markov Model con emisión Gaussiana.

    Estados latentes: K (2-4 para monzón activo/break).
    Observaciones: precipitación continua (o binarizada a 0/1).

    Parámetros:
        pi: distribución inicial de estados.
        A: matriz de transición (K x K).
        mu: medias de emisión por estado.
        sigma: desviaciones estándar de emisión por estado.
    """

    n_states: int = 3
    pi: np.ndarray = field(default_factory=lambda: np.ones(3) / 3)
    A: np.ndarray = field(default_factory=lambda: np.ones((3, 3)) / 3)
    mu: np.ndarray = field(default_factory=lambda: np.array([0.0, 1.0, 2.0]))
    sigma: np.ndarray = field(default_factory=lambda: np.ones(3))
    fitted: bool = False

    # --- Atributos de salida ---
    log_likelihood: float = 0.0
    states_history: np.ndarray = field(default_factory=lambda: np.array([], dtype=int))

    # --- Entrenamiento ---
    def fit(
        self,
        observations: np.ndarray,
        max_iter: int = 100,
        tol: float = 1e-4,
        random_state: int | None = None,
    ) -> HMM:
        """Entrena con Baum-Welch (EM).

        Args:
            observations: array 1D de observaciones (precipitación).
            max_iter: máximo de iteraciones EM.
            tol: convergencia en log-verosimilitud.
            random_state: seed para inicialización aleatoria.
        """
        if random_state is not None:
            np.random.seed(random_state)

        K = self.n_states

        # Inicializar parámetros aleatoriamente si no están fitted
        if not self.fitted:
            self.A = np.random.dirichlet(np.ones(K), size=K)
            self.pi = np.random.dirichlet(np.ones(K))
            self.mu = np.linspace(observations.min(), observations.max(), K)
            self.sigma = np.abs(np.random.randn(K)) + 0.1

        prev_ll = -np.inf
        for i in range(max_iter):
            # E-step: Forward-Backward
            alpha, beta, gamma, xi, scale = self._forward_backward(observations)

            # M-step: actualizar parámetros
            self._maximize(observations, gamma, xi)

            # Log-verosimilitud
            self.log_likelihood = self._compute_log_likelihood(scale)

            if abs(self.log_likelihood - prev_ll) < tol:
                break
            prev_ll = self.log_likelihood

        self.fitted = True
        return self

    def _forward_backward(self, observations: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Forward-Backward algorithm.

        Returns:
            alpha: forward probabilities (n, K).
            beta: backward probabilities (n, K).
            gamma: posterior state probabilities (n, K).
            xi: transition posteriors (n-1, K, K).
        """
        n = len(observations)
        K = self.n_states

        # Emission probabilities
        emissions = self._emission_prob(observations)  # (n, K)

        # Forward (con scaling para estabilidad numérica)
        alpha = np.zeros((n, K))
        alpha[0] = self.pi * emissions[0]
        scale = np.ones(n)
        s = alpha[0].sum()
        if s > 0:
            alpha[0] /= s
            scale[0] = s
        else:
            alpha[0] = 1.0 / K
        for t in range(1, n):
            for j in range(K):
                alpha[t, j] = emissions[t, j] * np.dot(alpha[t - 1], self.A[:, j])
            s = alpha[t].sum()
            if s > 0:
                alpha[t] /= s
                scale[t] = s
            else:
                alpha[t] = 1.0 / K
                scale[t] = 1.0

        # Backward
        beta = np.zeros((n, K))
        beta[n - 1] = 1.0
        for t in range(n - 2, -1, -1):
            for i in range(K):
                beta[t, i] = np.dot(
                    self.A[i, :] * emissions[t + 1] * beta[t + 1],
                    np.ones(K),
                )

        # Gamma: P(state=k | observations)
        gamma = alpha * beta
        gamma = np.where(np.isfinite(gamma), gamma, 1.0 / K)
        row_sums = gamma.sum(axis=1, keepdims=True)
        row_sums = np.where(row_sums == 0, 1.0, row_sums)
        gamma /= row_sums

        # Xi: P(state_t=i, state_{t+1}=j | observations)
        xi = np.zeros((n - 1, K, K))
        for t in range(n - 1):
            for i in range(K):
                for j in range(K):
                    xi[t, i, j] = alpha[t, i] * self.A[i, j] * emissions[t + 1, j] * beta[t + 1, j]
            xi_sum = xi[t].sum()
            if xi_sum > 0:
                xi[t] /= xi_sum
            else:
                xi[t] = 1.0 / (K * K)

        return alpha, beta, gamma, xi, scale

    def _emission_prob(self, observations: np.ndarray) -> np.ndarray:
        """Probabilidad de emisión Gaussiana (normalizada para estabilidad)."""
        n = len(observations)
        K = self.n_states
        sigma_safe = np.maximum(self.sigma, 0.01)
        log_probs = np.zeros((n, K))
        for k in range(K):
            diff = observations - self.mu[k]
            log_probs[:, k] = -0.5 * (diff / sigma_safe[k]) ** 2 - np.log(sigma_safe[k])
        # Normalizar filas para evitar underflow
        log_probs -= log_probs.max(axis=1, keepdims=True)
        probs = np.exp(log_probs)
        row_sums = probs.sum(axis=1, keepdims=True)
        row_sums = np.where(row_sums == 0, 1.0, row_sums)
        probs /= row_sums
        return probs

    def _maximize(
        self,
        observations: np.ndarray,
        gamma: np.ndarray,
        xi: np.ndarray,
    ) -> None:
        """M-step: maximizar log-verosimilitud."""
        K = self.n_states

        # Initial distribution
        self.pi = gamma[0]
        self.pi /= self.pi.sum()

        # Transition matrix
        xi_sum = xi.sum(axis=0)  # (K, K)
        gamma_sum_except_last = gamma[:-1].sum(axis=0)  # (K,)
        self.A = xi_sum / gamma_sum_except_last[:, np.newaxis]

        # Emission parameters (Gaussian)
        for k in range(K):
            # Weighted mean
            self.mu[k] = np.dot(gamma[:, k], observations) / gamma[:, k].sum()
            # Weighted std
            diff = observations - self.mu[k]
            self.sigma[k] = np.sqrt(np.dot(gamma[:, k], diff**2) / gamma[:, k].sum())

    def _compute_log_likelihood(self, scale: np.ndarray) -> float:
        """Computa log-verosimilitud final con scaling."""
        safe_scale = np.maximum(scale, 1e-300)
        return float(-np.sum(np.log(safe_scale)))

    # --- Decodificación ---
    def viterbi(self, observations: np.ndarray) -> np.ndarray:
        """Algoritmo de Viterbi para decodificar estados latentes.

        Args:
            observations: array 1D de observaciones.

        Returns:
            Array de estados latentes decodificados.
        """
        n = len(observations)
        K = self.n_states
        emissions = self._emission_prob(observations)

        # Viterbi
        delta = np.zeros((n, K))
        psi = np.zeros((n, K), dtype=int)

        delta[0] = np.log(self.pi + 1e-300) + np.log(emissions[0] + 1e-300)
        psi[0] = 0

        for t in range(1, n):
            for j in range(K):
                probs = delta[t - 1] + np.log(self.A[:, j] + 1e-300)
                psi[t, j] = int(np.argmax(probs))
                delta[t, j] = probs[psi[t, j]] + np.log(emissions[t, j] + 1e-300)

        # Backtrack
        states = np.zeros(n, dtype=int)
        states[n - 1] = int(np.argmax(delta[n - 1]))
        for t in range(n - 2, -1, -1):
            states[t] = psi[t + 1, states[t + 1]]

        return states

    # --- Evaluación OOS ---
    def crps_by_state(self, observations: np.ndarray, true_states: np.ndarray | None = None) -> dict[str, float]:
        """CRPS por estado latente en datos out-of-sample.

        Args:
            observations: array 1D de observaciones de prueba.
            true_states: estados verdaderos (si disponibles).

        Returns:
            Dict con CRPS por estado y métricas globales.
        """
        pred_states = self.viterbi(observations)

        # CRPS: promedio de |pred - obs| por estado
        crps_per_state: dict[int, list[float]] = {k: [] for k in range(self.n_states)}

        for t in range(len(observations)):
            pred = self.mu[pred_states[t]]
            obs = observations[t]
            crps = abs(pred - obs)
            crps_per_state[pred_states[t]].append(crps)

        result: dict[str, float] = {}
        for k in range(self.n_states):
            if crps_per_state[k]:
                result[f"crps_state_{k}"] = float(np.mean(crps_per_state[k]))
            else:
                result[f"crps_state_{k}"] = float("nan")

        # Global CRPS
        all_crps = []
        for k in range(self.n_states):
            all_crps.extend(crps_per_state[k])
        result["crps_global"] = float(np.mean(all_crps)) if all_crps else float("nan")

        # Accuracy si hay estados verdaderos
        if true_states is not None:
            correct = np.sum(pred_states == true_states)
            result["accuracy"] = float(correct / len(true_states))

        return result

    # --- Comparación con Markov crudo ---
    def compare_vs_markov(
        self,
        observations: np.ndarray,
        true_states: np.ndarray | None = None,
        n_states_markov: int = 3,
    ) -> dict[str, float]:
        """Compara CRPS del HMM vs Markov de orden 1 crudo.

        Args:
            observations: datos de prueba.
            true_states: estados verdaderos.
            n_states_markov: número de estados del Markov crudo.

        Returns:
            Dict con CRPS HMM y Markov, y diferencia.
        """
        crps_hmm = self.crps_by_state(observations, true_states)

        # Markov crudo: bins observados
        bins = np.linspace(observations.min(), observations.max(), n_states_markov + 1)
        markov_states = np.digitize(observations, bins) - 1
        markov_states = np.clip(markov_states, 0, n_states_markov - 1)

        markov_pred = np.zeros(len(observations))
        for t in range(len(observations)):
            markov_pred[t] = bins[markov_states[t]]

        crps_markov = float(np.mean(np.abs(markov_pred - observations)))

        return {
            "crps_hmm": crps_hmm.get("crps_global", float("nan")),
            "crps_markov": crps_markov,
            "improvement": crps_hmm.get("crps_global", 0) - crps_markov,
        }

    # --- Persistencia ---
    def to_dict(self) -> dict[str, Any]:
        return {
            "n_states": self.n_states,
            "pi": self.pi.tolist(),
            "A": self.A.tolist(),
            "mu": self.mu.tolist(),
            "sigma": self.sigma.tolist(),
            "log_likelihood": self.log_likelihood,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> HMM:
        hmm = cls(n_states=d["n_states"])
        hmm.pi = np.array(d["pi"])
        hmm.A = np.array(d["A"])
        hmm.mu = np.array(d["mu"])
        hmm.sigma = np.array(d["sigma"])
        hmm.log_likelihood = d.get("log_likelihood", 0.0)
        hmm.fitted = True
        return hmm

    def __repr__(self) -> str:
        return f"HMM(K={self.n_states}, pi={self.pi.round(2)}, ll={self.log_likelihood:.2f}, fitted={self.fitted})"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m mal_data_climate.ml.hmm",
        description="HMM con estados latentes para captura de ciclos activo/break.",
    )
    parser.add_argument("--demo", action="store_true", help="ejecuta con datos sintéticos")
    args = parser.parse_args(argv)

    if args.demo:
        rng = np.random.default_rng(42)
        # Generar datos: mezcla de dos fases (activo/break)
        n = 500
        true_states = np.zeros(n, dtype=int)
        # Fase activa (mu=5), fase break (mu=1)
        phase_start: int = 0
        while phase_start < n:
            phase = rng.integers(0, 2)
            length = rng.integers(30, 100)
            end = int(min(phase_start + length, n))  # type: ignore[call-overload]
            true_states[phase_start:end] = phase
            phase_start = int(end)

        # Observaciones con ruido
        mu_active, mu_break = 5.0, 1.0
        observations = np.where(
            true_states == 0,
            rng.normal(mu_break, 1.0, n),
            rng.normal(mu_active, 1.0, n),
        )

        # Entrenar HMM con 2 estados
        hmm = HMM(n_states=2)
        hmm.fit(observations, max_iter=50, random_state=42)

        # Decodificar
        hmm.viterbi(observations)

        # Evaluación
        crps = hmm.crps_by_state(observations, true_states)
        comparison = hmm.compare_vs_markov(observations, true_states)

        print(f"HMM: K={hmm.n_states}, ll={hmm.log_likelihood:.2f}")
        print(f"A: {hmm.A.round(3)}")
        print(f"mu: {hmm.mu.round(2)}")
        print(f"Accuracy: {crps.get('accuracy', 'N/A')}")
        print(f"CRPS global: {crps.get('crps_global', 'N/A'):.3f}")
        print(f"CRPS HMM: {comparison['crps_hmm']:.3f}")
        print(f"CRPS Markov: {comparison['crps_markov']:.3f}")
        print(f"Mejora HMM: {comparison['improvement']:+.3f}")

        return 0
    else:
        print("uso: --demo para datos sintéticos")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
