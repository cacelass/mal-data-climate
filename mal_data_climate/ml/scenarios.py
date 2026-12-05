"""Escenarios what-if de calentamiento (CLIMATE-011).

Ganchos de escenario en la cadena de calculo:
- +0.5C adicional -> trayectorias MC consistentes
- Ano Nino con doble frecuencia
- Output: comparativa de escenarios (trayectorias + estadisticas)

    python -m mal_data_climate.ml.scenarios
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from typing import Any

import numpy as np


@dataclass
class ScenarioHook:
    """Gancho de escenario para modificar parametros del modelo."""

    name: str
    description: str
    params: dict[str, float] = field(default_factory=dict)

    def apply(self, params: dict[str, float]) -> dict[str, float]:
        modified = params.copy()
        modified.update(self.params)
        return modified


@dataclass
class WarmingScenario(ScenarioHook):
    """Escenario de calentamiento adicional."""

    temp_anomaly: float = 0.0
    enso_multiplier: float = 1.0

    def apply(self, params: dict[str, float]) -> dict[str, float]:
        modified = super().apply(params)
        modified["temp_offset"] = modified.get("temp_offset", 0.0) + self.temp_anomaly
        return modified


@dataclass
class ENSODoubledScenario(ScenarioHook):
    """Escenario: ano Nino con doble frecuencia."""

    enso_multiplier: float = 2.0

    def apply(self, params: dict[str, float]) -> dict[str, float]:
        modified = super().apply(params)
        modified["enso_freq_mult"] = modified.get("enso_freq_mult", 1.0) * self.enso_multiplier
        return modified


@dataclass
class ScenarioResult:
    """Resultado de un escenario (trayectorias + estadisticas)."""

    scenario_name: str
    n_simulations: int
    n_steps: int
    trajectories: np.ndarray
    mean: np.ndarray
    p95: np.ndarray
    p05: np.ndarray
    mean_end: float
    end_p95: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "scenario_name": self.scenario_name,
            "n_simulations": self.n_simulations,
            "mean_end": round(self.mean_end, 2),
            "end_p95": round(self.end_p95, 2),
            "mean": self.mean.tolist(),
            "p95": self.p95.tolist(),
            "p05": self.p05.tolist(),
        }


class ScenarioManager:
    """Gestion de escenarios what-if."""

    def __init__(self, n_simulations: int = 1000, n_steps: int = 24) -> None:
        self.n_simulations = n_simulations
        self.n_steps = n_steps
        self.scenarios: list[ScenarioHook] = []
        self.base_params: dict[str, float] = {
            "temp_offset": 0.0,
            "enso_freq_mult": 1.0,
            "rainfall_bias": 0.0,
        }

    def add_scenario(self, hook: ScenarioHook) -> ScenarioManager:
        self.scenarios.append(hook)
        return self

    def simulate(
        self,
        hook: ScenarioHook,
        rng: np.random.Generator | None = None,
    ) -> np.ndarray:
        if rng is None:
            rng = np.random.default_rng()

        params = hook.apply(self.base_params)

        trend = np.linspace(0, params["temp_offset"], self.n_steps)
        noise = rng.normal(0, 0.5, (self.n_simulations, self.n_steps))

        enso_freq = params["enso_freq_mult"] * 0.1
        enso = np.sin(2 * np.pi * enso_freq * np.arange(self.n_steps))
        enso = np.broadcast_to(enso, (self.n_simulations, self.n_steps))

        trajectories = trend + enso + noise
        return trajectories

    def compute_statistics(self, trajectories: np.ndarray) -> ScenarioResult:
        mean = np.mean(trajectories, axis=0)
        p95 = np.percentile(trajectories, 95, axis=0)
        p05 = np.percentile(trajectories, 5, axis=0)

        return ScenarioResult(
            scenario_name="",
            n_simulations=trajectories.shape[0],
            n_steps=trajectories.shape[1],
            trajectories=trajectories,
            mean=mean,
            p95=p95,
            p05=p05,
            mean_end=float(mean[-1]),
            end_p95=float(p95[-1]),
        )

    def run_scenario(
        self,
        hook: ScenarioHook,
        rng: np.random.Generator | None = None,
    ) -> ScenarioResult:
        trajectories = self.simulate(hook, rng)
        result = self.compute_statistics(trajectories)
        result.scenario_name = hook.name
        return result

    def compare_scenarios(
        self,
        rng: np.random.Generator | None = None,
    ) -> list[ScenarioResult]:
        if rng is None:
            rng = np.random.default_rng(42)

        results = []
        for hook in self.scenarios:
            result = self.run_scenario(hook, rng)
            results.append(result)

        return results

    def get_summary(self, results: list[ScenarioResult]) -> dict[str, Any]:
        summary: dict[str, Any] = {"scenarios": [], "comparison": {}}
        for r in results:
            summary["scenarios"].append(r.to_dict())
            summary["comparison"][r.scenario_name] = {
                "mean_end": round(r.mean_end, 2),
                "end_p95": round(r.end_p95, 2),
                "mean_range": round(float(r.mean[-1] - r.mean[0]), 2),
            }
        return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m mal_data_climate.ml.scenarios",
        description="Escenarios what-if de calentamiento (CLIMATE-011).",
    )
    parser.add_argument("--demo", action="store_true", help="datos sinteticos")
    args = parser.parse_args(argv)

    if args.demo:
        rng = np.random.default_rng(42)
        mgr = ScenarioManager(n_simulations=1000, n_steps=24)

        mgr.add_scenario(
            WarmingScenario(
                name="+0.5C adicional",
                description="Calentamiento adicional de 0.5C",
                temp_anomaly=0.5,
            )
        )
        mgr.add_scenario(
            ENSODoubledScenario(
                name="Nino doble frecuencia",
                description="Ano Nino con doble frecuencia",
                enso_multiplier=2.0,
            )
        )
        mgr.add_scenario(
            WarmingScenario(
                name="+1.0C + Nino doble",
                description="Combinacion: +1C y Nino doble",
                temp_anomaly=1.0,
                enso_multiplier=2.0,
            )
        )

        results = mgr.compare_scenarios(rng)
        summary = mgr.get_summary(results)
        print(json.dumps(summary, indent=2))

        return 0
    else:
        print("uso: --demo para datos sinteticos")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
