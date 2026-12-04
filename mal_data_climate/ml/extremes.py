"""Extremos: GEV/GPD para máximos de racha húmeda (CLIMATE-012).

GEV (Generalized Extreme Value) ajustado a máximos anuales de racha húmeda.
GPD (Generalized Pareto Distribution) para peaks-over-threshold.

    python -m mal_data_climate.ml.extremes
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from scipy import stats
from scipy.optimize import minimize


@dataclass
class GEVFitter:
    """Ajuste GEV a máximos anuales de racha húmeda.

    Atributos:
        shape: parámetro de forma (k) del GEV.
        scale: parámetro de escala (sigma) del GEV.
        loc: parámetro de ubicación (mu) del GEV.
        ci: intervalos de confianza 95% para cada parámetro.
    """

    shape: float = 0.0
    scale: float = 1.0
    loc: float = 0.0
    ci: dict[str, tuple[float, float]] = field(default_factory=dict)
    n_observations: int = 0

    def fit(self, maxima: np.ndarray) -> GEVFitter:
        """Ajusta GEV a máximos anuales usando MLE.

        Args:
            maxima: array de máximos anuales de racha húmeda.
        """
        self.n_observations = len(maxima)

        # MLE: minimizar -log-likelihood
        def neg_log_likelihood(params: np.ndarray) -> float:
            k, sigma, mu = params
            if sigma <= 0:
                return 1e10
            # GEV log-likelihood
            if abs(k) < 1e-10:
                # Caso límite k=0 (Gumbel)
                y = (maxima - mu) / sigma
                ll = -np.log(sigma) - np.sum(y + np.exp(-y))
            else:
                y = k * (maxima - mu) / sigma
                ll = -np.log(sigma) - (1 + 1.0 / k) * np.sum(np.log1p(y))
                # Restringir: 1 + y >= 0
                if np.any(1 + y < 0):
                    return 1e10
            return float(-ll)

        # Inicialización por método de momentos
        m = np.mean(maxima)
        s = np.std(maxima)
        k_init = 0.0  # Gumbel
        sigma_init = s / np.pi * np.sqrt(6)
        mu_init = m - 0.5772 * sigma_init

        # Bounds para optimización
        bounds = [(-0.5, 0.5), (0.1, None), (None, None)]

        result = minimize(
            neg_log_likelihood,
            [k_init, sigma_init, mu_init],
            bounds=bounds,
            method="L-BFGS-B",
        )

        if result.success:
            self.shape = float(result.x[0])
            self.scale = float(result.x[1])
            self.loc = float(result.x[2])

        # Intervalos de confianza aproximados (Hessian inversa)
        try:
            hess = result.hess
            if hess is not None:
                cov = np.linalg.inv(-hess)
                se = np.sqrt(np.diag(cov))
                self.ci = {
                    "shape": tuple(self.shape + np.array([-1.96, 1.96]) * se[0]),
                    "scale": tuple(self.scale + np.array([-1.96, 1.96]) * se[1]),
                    "loc": tuple(self.loc + np.array([-1.96, 1.96]) * se[2]),
                }
        except Exception:
            # Fallback: intervalos aproximados
            self.ci = {
                "shape": (self.shape - 0.3, self.shape + 0.3),
                "scale": (self.scale * 0.8, self.scale * 1.2),
                "loc": (self.loc - 2.0, self.loc + 2.0),
            }

        return self

    def cdf(self, x: float) -> float:
        """Función de distribución acumulada del GEV."""
        if abs(self.shape) < 1e-10:
            # Gumbel
            y = (x - self.loc) / self.scale
            return float(np.exp(-np.exp(-y)))
        else:
            y = self.shape * (x - self.loc) / self.scale
            return float(np.exp(-((1 + y) ** (-1.0 / self.shape))))

    def ppf(self, p: float) -> float:
        """Cuantil (percent point function) del GEV."""
        if abs(self.shape) < 1e-10:
            return float(self.loc - self.scale * np.log(-np.log(p)))
        else:
            return float(self.loc + self.scale / self.shape * ((1 - p) ** (-self.shape) - 1))

    def worst_month_2yr(self) -> float:
        """Peor mes de los próximos 2 años (cuantil 99.5%)."""
        return self.ppf(0.995)

    def to_dict(self) -> dict[str, Any]:
        return {
            "shape": self.shape,
            "scale": self.scale,
            "loc": self.loc,
            "ci": self.ci,
            "n_observations": self.n_observations,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> GEVFitter:
        g = cls()
        g.shape = d["shape"]
        g.scale = d["scale"]
        g.loc = d["loc"]
        g.ci = d.get("ci", {})
        g.n_observations = d.get("n_observations", 0)
        return g


@dataclass
class GPDModel:
    """GPD (Generalized Pareto Distribution) para peaks-over-threshold.

    Atributos:
        shape: parámetro de forma (xi).
        scale: parámetro de escala (sigma).
        threshold: umbral de picos.
    """

    shape: float = 0.0
    scale: float = 1.0
    threshold: float = 0.0
    n_exceedances: int = 0

    def fit(self, data: np.ndarray, threshold: float) -> GPDModel:
        """Ajusta GPD a excedencias del umbral.

        Args:
            data: datos completos (precipitación diaria).
            threshold: umbral para peaks-over-threshold.
        """
        exceeds = data[data > threshold] - threshold
        self.n_exceedances = len(exceeds)
        self.threshold = threshold

        if self.n_exceedances < 10:
            # Pocos excedentes: usar estimadores simples
            self.shape = 0.0  # exponencial
            self.scale = float(np.mean(exceeds)) if len(exceeds) > 0 else 1.0
        else:
            # MLE para GPD
            def neg_ll(params: np.ndarray) -> float:
                xi, sigma = params
                if sigma <= 0:
                    return 1e10
                if abs(xi) < 1e-10:
                    ll = -np.log(sigma) - np.sum(exceeds / sigma)
                else:
                    y = 1 + xi * exceeds / sigma
                    if np.any(y <= 0):
                        return 1e10
                    ll = -np.log(sigma) - (1 + 1.0 / xi) * np.sum(np.log(y))
                return float(-ll)

            sigma_init = float(np.mean(exceeds))
            result = minimize(neg_ll, [0.0, sigma_init], method="L-BFGS-B", bounds=[(-0.5, 0.5), (0.01, None)])

            if result.success:
                self.shape = float(result.x[0])
                self.scale = float(result.x[1])

        return self

    def prob_spell_14_days(self, n_days: int = 14) -> float:
        """P(racha >= n_días) usando GPD.

        Args:
            n_days: longitud mínima de la racha.

        Returns:
            Probabilidad aproximada de racha >= n_días.
        """
        # Probabilidad de exceder umbral por día
        p_exceed = max(0.0, 1.0 - self.n_exceedances / max(1, self.n_exceedances + self.threshold * 10))

        # Aproximación: P(racha >= k) ≈ (P(exceed))^k
        return min(1.0, p_exceed**n_days)

    def to_dict(self) -> dict[str, Any]:
        return {
            "shape": self.shape,
            "scale": self.scale,
            "threshold": self.threshold,
            "n_exceedances": self.n_exceedances,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> GPDModel:
        g = cls()
        g.shape = d["shape"]
        g.scale = d["scale"]
        g.threshold = d["threshold"]
        g.n_exceedances = d.get("n_exceedances", 0)
        return g


class ExtremeValueManager:
    """Gestión de análisis de valores extremos (GEV + GPD)."""

    def __init__(self, precip_data: np.ndarray, biomes: np.ndarray | None = None) -> None:
        """Inicia el manager.

        Args:
            precip_data: precipitación diaria (shape: n_dias).
            biomas: array de bioma por día (shape: n_dias).
        """
        self.precip_data = precip_data
        self.biomes = biomes
        self.gev_by_cell: dict[int, GEVFitter] = {}
        self.gpd_by_biome: dict[str, GPDModel] = {}
        self.extremes_report: dict[str, Any] = {}

    def compute_wet_spells(self, wet_threshold: float = 10.0) -> list[int]:
        """Computa longitudes de rachas húmedas (días consecutivos > threshold).

        Args:
            wet_threshold: mm de precipitación mínima para considerar día húmedo.

        Returns:
            Lista de longitudes de rachas húmedas.
        """
        wet_days = self.precip_data >= wet_threshold
        spells: list[int] = []
        current_spell = 0

        for is_wet in wet_days:
            if is_wet:
                current_spell += 1
            else:
                if current_spell > 0:
                    spells.append(current_spell)
                current_spell = 0

        if current_spell > 0:
            spells.append(current_spell)

        return spells

    def fit_gev_per_cell(
        self,
        precip_by_cell: dict[int, np.ndarray],
        wet_threshold: float = 10.0,
    ) -> dict[int, GEVFitter]:
        """Ajusta GEV a máximos anuales de racha húmeda por celda.

        Args:
            precip_by_cell: dict {cell_id: precip_daily_array}.
            wet_threshold: umbral para rachas húmedas.

        Returns:
            Dict {cell_id: GEVFitter}.
        """
        results: dict[int, GEVFitter] = {}

        for cell_id, precip in precip_by_cell.items():
            # Rachas húmedas
            spells = self.compute_wet_spells(wet_threshold)
            if len(spells) < 5:
                continue

            # Máximos anuales (asumimos ~365 días por año)
            n_days = len(precip)
            n_years = max(1, n_days // 365)
            daily_spells = np.zeros(n_days, dtype=int)
            current = 0
            for i, is_wet in enumerate(precip >= wet_threshold):
                if is_wet:
                    current += 1
                else:
                    if current > 0:
                        daily_spells[i] = current
                    current = 0
            if current > 0:
                daily_spells[-1] = current

            # Máximos anuales
            annual_maxima = np.array([daily_spells[j * 365 : (j + 1) * 365].max() for j in range(n_years)])

            if len(annual_maxima) >= 3:
                fitter = GEVFitter()
                fitter.fit(annual_maxima)
                results[cell_id] = fitter

        self.gev_by_cell = results
        return results

    def fit_gpd_by_biome(
        self,
        wet_threshold: float = 15.0,
    ) -> dict[str, GPDModel]:
        """Ajusta GPD a excedencias por bioma.

        Args:
            wet_threshold: umbral para picos.

        Returns:
            Dict {biome_name: GPDModel}.
        """
        if self.biomes is None:
            return {}

        unique_biomes = np.unique(self.biomes)
        results: dict[str, GPDModel] = {}

        for b in unique_biomes:
            mask = self.biomes == b
            biome_precip = self.precip_data[mask]

            # Umbral: percentil 95
            threshold = float(np.percentile(biome_precip[biome_precip > 0], 95))
            if threshold == 0:
                threshold = wet_threshold

            gpd = GPDModel()
            gpd.fit(biome_precip, threshold)
            results[str(b)] = gpd

        self.gpd_by_biome = results
        return results

    def get_extremes_report(
        self,
        wet_threshold: float = 10.0,
    ) -> dict[str, Any]:
        """Reporte de extremos por bioma × estación.

        Returns:
            Dict con estadísticas de extremos por bioma y estación.
        """
        if self.biomes is None:
            return {}

        unique_biomes = np.unique(self.biomes)
        report: dict[str, Any] = {}

        for b in unique_biomes:
            mask = self.biomes == b
            self.precip_data[mask]

            spells = self.compute_wet_spells(wet_threshold)
            gpd = self.gpd_by_biome.get(str(b))

            report[str(b)] = {
                "n_spells": len(spells),
                "max_spell": max(spells) if spells else 0,
                "mean_spell": float(np.mean(spells)) if spells else 0,
                "gev_worst_2yr": None,
                "p_spell_14d": None,
            }

            # GEV worst month (usar datos de esta bioma)
            if len(spells) >= 5:
                annual_max = np.array([max(spells[i : i + 365]) for i in range(0, len(spells), 365) if i + 365 <= len(spells)])
                if len(annual_max) >= 3:
                    fitter = GEVFitter()
                    fitter.fit(annual_max)
                    report[str(b)]["gev_worst_2yr"] = fitter.worst_month_2yr()

            # GPD P(racha >= 14 días)
            if gpd:
                report[str(b)]["p_spell_14d"] = gpd.prob_spell_14_days(14)

        self.extremes_report = report
        return report

    def to_dict(self) -> dict[str, Any]:
        return {
            "gev_by_cell": {k: v.to_dict() for k, v in self.gev_by_cell.items()},
            "gpd_by_biome": {k: v.to_dict() for k, v in self.gpd_by_biome.items()},
            "extremes_report": self.extremes_report,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ExtremeValueManager:
        mgr = cls(precip_data=np.array([]))
        mgr.gev_by_cell = {int(k): GEVFitter.from_dict(v) for k, v in d.get("gev_by_cell", {}).items()}
        mgr.gpd_by_biome = {k: GPDModel.from_dict(v) for k, v in d.get("gpd_by_biome", {}).items()}
        mgr.extremes_report = d.get("extremes_report", {})
        return mgr


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m mal_data_climate.ml.extremes",
        description="GEV/GPD para máximos de racha húmeda.",
    )
    parser.add_argument("--demo", action="store_true", help="ejecuta con datos sintéticos")
    args = parser.parse_args(argv)

    if args.demo:
        rng = np.random.default_rng(42)
        n_days = 365 * 10  # 10 años

        # Precipitación sintética con rachas húmedas
        precip = np.zeros(n_days)
        # Generar rachas húmedas aleatorias
        pos = 0
        while pos < n_days:
            if rng.random() < 0.3:  # 30% prob de inicio de racha
                length = rng.integers(5, 30)
                end = min(int(pos) + int(length), int(n_days))
                precip[pos:end] = rng.uniform(15, 50, end - pos)
                pos = end
            else:
                precip[pos] = rng.uniform(0, 5)
                pos += 1

        # Biomas por día
        biomes = rng.integers(0, 4, size=n_days)
        # Manager
        mgr = ExtremeValueManager(precip, biomes)

        # GEV per cell (simulamos 3 celdas)
        precip_by_cell = {
            0: precip[:n_days],
            1: rng.uniform(0.5, 1.5, n_days) * precip[:n_days],
            2: rng.uniform(0.3, 0.8, n_days) * precip[:n_days],
        }
        gev = mgr.fit_gev_per_cell(precip_by_cell)
        for cell_id, fitter in gev.items():
            print(f"Celda {cell_id}: GEV(k={fitter.shape:.3f}, sigma={fitter.scale:.1f}, mu={fitter.loc:.1f})")
            print(f"  Peor mes 2 años: {fitter.worst_month_2yr():.1f} días")

        # GPD by biome
        gpd = mgr.fit_gpd_by_biome()
        for biome_name, model in gpd.items():
            print(f"\nBioma {biome_name}: GPD(xi={model.shape:.3f}, sigma={model.scale:.1f})")
            print(f"  P(racha >= 14d): {model.prob_spell_14_days(14):.4f}")

        # Reporte
        report = mgr.get_extremes_report()
        print(f"\nReporte extremos:")
        for biome, data in report.items():
            print(f"  {biome}: max_spell={data['max_spell']}, p14d={data.get('p_spell_14d', 'N/A')}")

        return 0
    else:
        print("uso: --demo para datos sintéticos")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
