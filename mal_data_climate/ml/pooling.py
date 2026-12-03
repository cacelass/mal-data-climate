"""Pooling jerárquico estilo Maher (CLIMATE-002).

Modelo de Poisson jerárquico para estimar lambdas (razones de transición)
por celda con contracción hacia el prior de bioma.

    lambda_i = exp(mu + efecto_bioma[bioma_i] + efecto_celda_i)

El shrinkage se calcula a partir de la varianza de los datos, no como
factor fijo.

    python -m mal_data_climate.ml.pooling
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np


@dataclass
class HierarchicalPool:
    """Pooling jerárquico de Maher para transiciones por bioma.

    Cada celda tiene un lambda observado (razón de transición). El modelo
    contrae los lambdas hacia el prior de bioma según la incertidumbre
    observada (shrinkage calculado de la varianza).

    Parámetros del modelo:
        mu: intercept global (log-scale).
        efecto_bioma: array de efectos por bioma.
        sigma_bioma: dispersión entre biomas (hyperparámetro).
        sigma_celda: dispersión entre celdas dentro de un bioma.
    """

    mu: float = 0.0
    efecto_bioma: np.ndarray = field(default_factory=lambda: np.array([0.0, 0.0, 0.0, 0.0]))
    sigma_bioma: float = 1.0
    sigma_celda: float = 1.0
    biomas: np.ndarray = field(default_factory=lambda: np.array([], dtype=int))
    n_celdas: int = 0
    fitted: bool = False

    # --- Atributos de salida ---
    shrinkage: np.ndarray = field(default_factory=lambda: np.array([]))
    lambda_posterior: np.ndarray = field(default_factory=lambda: np.array([]))

    # --- Métodos de ajuste ---
    def fit(
        self,
        lambdas_obs: np.ndarray,
        biomas: np.ndarray | None = None,
        sigma_bioma_prior: float = 1.0,
        sigma_celda_prior: float = 1.0,
    ) -> HierarchicalPool:
        """Ajusta el modelo jerárquico.

        Args:
            lambdas_obs: lambdas observados por celda (log-scale).
            biomas: asignación de bioma por celda.
            sigma_bioma_prior: prior para dispersión entre biomas.
            sigma_celda_prior: prior para dispersión entre celdas.
        """
        if biomas is None:
            raise ValueError("biomas es obligatorio para el pooling")

        self.biomas = np.asarray(biomas, dtype=int)
        self.n_celdas = len(lambdas_obs)
        self.sigma_bioma = sigma_bioma_prior
        self.sigma_celda = sigma_celda_prior

        y = np.asarray(lambdas_obs)

        # 1. Estimación MLE por bioma (media en log-scale)
        efectos_bioma = np.zeros(4)
        for b in range(4):
            mask = self.biomas == b
            if mask.sum() > 0:
                efectos_bioma[b] = y[mask].mean()
            else:
                efectos_bioma[b] = 0.0

        self.mu = float(y.mean())
        self.efecto_bioma = efectos_bioma

        # 2. Shrinkage por celda (estilo James-Stein / Maher)
        # Varianza observada dentro de cada bioma
        var_celda = np.zeros(4)
        n_por_bioma = np.zeros(4, dtype=int)
        for b in range(4):
            mask = self.biomas == b
            n_por_bioma[b] = mask.sum()
            if n_por_bioma[b] > 1:
                var_celda[b] = y[mask].var(ddof=1)
            else:
                var_celda[b] = 1.0  # default si solo 1 celda

        # Shrinkage: cuanto mayor es var_celda vs var_bioma, menos contracción
        # s_i^2 / (s_i^2 + sigma_bioma^2) -> peso en el local
        self.shrinkage = np.empty(self.n_celdas)
        for b in range(4):
            mask = self.biomas == b
            if n_por_bioma[b] == 0:
                continue
            s2_celda = var_celda[b]
            s2_bioma = self.sigma_bioma**2
            # Factor de contracción (0 = full global, 1 = full local)
            self.shrinkage[mask] = s2_bioma / (s2_celda + s2_bioma)

        # 3. Posterior: mezcla de local y global por celda
        # lambda_post = shrinkage * efecto_local + (1 - shrinkage) * efecto_global
        efecto_local = efectos_bioma[self.biomas]
        efecto_global = self.mu
        self.lambda_posterior = self.shrinkage * efecto_local + (1.0 - self.shrinkage) * efecto_global

        self.fitted = True
        return self

    # --- Predicción ---
    def predict(self, biomas: np.ndarray | None = None) -> np.ndarray:
        """Predice lambdas ajustados para nuevas celdas.

        Args:
            biomas: asignación de bioma por celda (usa los del fit si None).

        Returns:
            Lambdas ajustados en escala original (exp(log-scale)).
        """
        if biomas is not None:
            biomas = np.asarray(biomas, dtype=int)
        else:
            biomas = self.biomas

        efecto_local = self.efecto_bioma[biomas]
        efecto_global = self.mu

        # Reusar shrinkage si tiene el mismo número de celdas y mismos biomas
        if len(biomas) == self.n_celdas and np.array_equal(biomas, self.biomas):
            shr = self.shrinkage
        else:
            # Recalcular shrinkage para nuevo conjunto
            n_biomas = 4
            shr = np.empty(len(biomas))
            for b in range(n_biomas):
                mask = biomas == b
                n_b = mask.sum()
                if n_b == 0:
                    shr[mask] = 0.5  # default
                else:
                    # Aproximar varianza local con la del fit
                    s2_local = max(self.sigma_celda**2, 0.1)
                    s2_bioma = self.sigma_bioma**2
                    shr[mask] = s2_bioma / (s2_local + s2_bioma)

        log_lambda = shr * efecto_local + (1.0 - shr) * efecto_global
        return np.exp(log_lambda)  # type: ignore[no-any-return]

    # --- Métricas ---
    def log_likelihood(self, lambdas_obs: np.ndarray) -> float:
        """Log-verosimilitud del modelo ajustado."""
        pred = self.lambda_posterior  # en log-scale
        # Normal aprox: log N(y; mu, sigma^2)
        sigma2 = self.sigma_celda**2
        ll = -0.5 * np.sum((np.log(lambdas_obs) - pred) ** 2 / sigma2 + np.log(2 * np.pi * sigma2))
        return float(ll)

    def shrinkage_summary(self) -> dict[int, float]:
        """Shrinkage medio por bioma."""
        result: dict[int, float] = {}
        for b in range(4):
            mask = self.biomas == b
            if mask.sum() > 0:
                result[b] = float(self.shrinkage[mask].mean())
            else:
                result[b] = 0.5
        return result

    # --- Persistencia ---
    def to_dict(self) -> dict[str, Any]:
        return {
            "mu": self.mu,
            "efecto_bioma": self.efecto_bioma.tolist(),
            "sigma_bioma": self.sigma_bioma,
            "sigma_celda": self.sigma_celda,
            "shrinkage": self.shrinkage.tolist() if self.fitted else [],
            "lambda_posterior": self.lambda_posterior.tolist() if self.fitted else [],
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> HierarchicalPool:
        pool = cls()
        pool.mu = d["mu"]
        pool.efecto_bioma = np.array(d["efecto_bioma"])
        pool.sigma_bioma = d["sigma_bioma"]
        pool.sigma_celda = d["sigma_celda"]
        if d.get("shrinkage"):
            pool.shrinkage = np.array(d["shrinkage"])
        if d.get("lambda_posterior"):
            pool.lambda_posterior = np.array(d["lambda_posterior"])
        pool.fitted = bool(d.get("shrinkage", []))
        return pool


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m mal_data_climate.ml.pooling",
        description="Pooling jerárquico de Maher para transiciones por bioma.",
    )
    parser.add_argument("--path", type=Path, default=None, help="ruta para guardar/cargar")
    parser.add_argument("--demo", action="store_true", help="ejecuta con datos sintéticos")
    args = parser.parse_args(argv)

    if args.demo:
        rng = np.random.default_rng(42)
        n_celdas = 200
        biomas = rng.integers(0, 4, size=n_celdas)
        # lambdas observados con ruido
        base = rng.uniform(-0.5, 0.5, size=4)[biomas]
        noise = rng.normal(0, 0.3, size=n_celdas)
        lambdas_obs = np.exp(base + noise)

        pool = HierarchicalPool()
        pool.fit(np.log(lambdas_obs), biomas, sigma_bioma_prior=0.5, sigma_celda_prior=0.3)

        print(f"pool: {n_celdas} celdas, 4 biomas")
        print(f"mu: {pool.mu:.3f}")
        print(f"efecto_bioma: {pool.efecto_bioma}")
        print(f"shrinkage summary: {pool.shrinkage_summary()}")
        pred = pool.predict()
        print(f"lambda posterior range: [{pred.min():.3f}, {pred.max():.3f}]")
        print(f"log-likelihood: {pool.log_likelihood(lambdas_obs):.1f}")

        if args.path:
            args.path.parent.mkdir(parents=True, exist_ok=True)
            json.dump(pool.to_dict(), open(args.path, "w"), indent=2)
            print(f"guardado en {args.path}")
    else:
        print("uso: --demo para datos sintéticos, --path para guardar/cargar")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
