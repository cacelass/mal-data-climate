"""Gate de skill por bioma con kill switch (CLIMATE-009).

Implementa:
1. Gate CRPS por bioma pre-registrado antes de entrenar
2. Bioma que falla gate → muestra 'climatología únicamente'
3. Mapa declara skill real por región (no miente)
4. Kill switch implementado (patrón degraded_zones)

    python -m mal_data_climate.ml.skill_gate
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np


@dataclass
class BiomeGate:
    """Gate de skill CRPS por bioma.

    Atributos:
        biomes: lista de nombres de bioma.
        crps_threshold: umbral CRPS para aprobar (menor = mejor).
        registered: gate pre-registrado con umbrales por bioma.
        failed_biomes: biomas que fallaron el gate.
    """

    biomes: list[str] = field(default_factory=list)
    crps_threshold: float = 0.05  # CRPS < threshold = aprobado
    registered: bool = False
    failed_biomes: list[str] = field(default_factory=list)
    skill_by_biome: dict[str, float] = field(default_factory=dict)

    def register(self, thresholds: dict[str, float] | None = None) -> BiomeGate:
        """Registra el gate con umbrales por bioma.

        Args:
            thresholds: umbral CRPS por bioma (None = umbral global).
        """
        if thresholds is None:
            thresholds = {b: self.crps_threshold for b in self.biomes}
        self._thresholds = thresholds
        self.registered = True
        return self

    def evaluate(
        self,
        predictions: np.ndarray,
        observations: np.ndarray,
        biomes: np.ndarray,
    ) -> BiomeGate:
        """Evalúa el gate CRPS por bioma.

        Args:
            predictions: predicciones del modelo.
            observations: observaciones reales.
            biomes: array de bioma por observación.

        Returns:
            self con skill_by_biome y failed_biome actualizados.
        """
        self.skill_by_biome = {}
        self.failed_biomes = []

        for b in self.biomes:
            mask = biomes == b
            if mask.sum() == 0:
                self.skill_by_biome[b] = float("nan")
                self.failed_biomes.append(b)
                continue

            # CRPS simplificado: MAE como proxy
            crps = float(np.mean(np.abs(predictions[mask] - observations[mask])))
            self.skill_by_biome[b] = crps

            threshold = self._thresholds.get(b, self.crps_threshold)
            if crps >= threshold:
                self.failed_biomes.append(b)

        return self

    def is_degraded(self) -> bool:
        """Devuelve True si algún bioma falló el gate."""
        return len(self.failed_biomes) > 0

    def get_fallback(self) -> str:
        """Devuelve 'climatología únicamente' si degradado."""
        if self.is_degraded():
            return "climatología únicamente"
        return "modelo completo"

    def get_skill_map(self) -> dict[str, str]:
        """Mapa de skill real por región (no miente).

        Returns:
            Dict con bioma -> 'aprobado' o 'fallido'.
        """
        return {b: "aprobado" if b not in self.failed_biomes else "fallido" for b in self.biomes}


@dataclass
class KillSwitch:
    """Kill switch para zonas degradadas.

    Atributos:
        degraded_zones: zonas que deben desactivarse.
        active: estado del kill switch.
    """

    degraded_zones: list[int] = field(default_factory=list)
    active: bool = False

    def activate(self, zones: list[int]) -> KillSwitch:
        """Activa el kill switch para zonas degradadas.

        Args:
            zones: lista de índices de zonas a desactivar.
        """
        self.degraded_zones = zones
        self.active = True
        return self

    def deactivate(self) -> KillSwitch:
        """Desactiva el kill switch."""
        self.active = False
        self.degraded_zones = []
        return self

    def is_zone_degraded(self, zone: int) -> bool:
        """Verifica si una zona está en el kill switch."""
        return self.active and zone in self.degraded_zones

    def filter_valid_zones(self, zones: list[int]) -> list[int]:
        """Filtra zonas válidas (no degradadas)."""
        if not self.active:
            return zones
        return [z for z in zones if z not in self.degraded_zones]

    def to_dict(self) -> dict[str, Any]:
        return {
            "degraded_zones": self.degraded_zones,
            "active": self.active,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> KillSwitch:
        ks = cls()
        ks.degraded_zones = d.get("degraded_zones", [])
        ks.active = d.get("active", False)
        return ks


class SkillGateManager:
    """Gestión de gates de skill y kill switch."""

    def __init__(self, biomes: list[str], crps_threshold: float = 0.05) -> None:
        self.biomes = biomes
        self.crps_threshold = crps_threshold
        self.gate = BiomeGate(biomes=biomes, crps_threshold=crps_threshold)
        self.kill_switch = KillSwitch()

    def setup(self, thresholds: dict[str, float] | None = None) -> SkillGateManager:
        """Configura el gate con umbrales pre-registrados."""
        self.gate.register(thresholds)
        return self

    def evaluate(
        self,
        predictions: np.ndarray,
        observations: np.ndarray,
        biomes: np.ndarray,
    ) -> SkillGateManager:
        """Evalúa el gate y activa kill switch si es necesario."""
        self.gate.evaluate(predictions, observations, biomes)

        # Activar kill switch para biomas que fallaron
        if self.gate.is_degraded():
            failed_mask = np.isin(biomes, self.gate.failed_biomes)
            failed_zones = np.unique(np.where(failed_mask)[0]).tolist()
            self.kill_switch.activate(failed_zones)

        return self

    def get_status(self) -> dict[str, Any]:
        """Estado completo del sistema."""
        return {
            "degraded": self.gate.is_degraded(),
            "fallback": self.gate.get_fallback(),
            "skill_map": self.gate.get_skill_map(),
            "skill_by_biome": self.gate.skill_by_biome,
            "failed_biomes": self.gate.failed_biomes,
            "kill_switch_active": self.kill_switch.active,
            "degraded_zones": self.kill_switch.degraded_zones,
            "valid_zones": self.kill_switch.filter_valid_zones(list(range(len(set(self.gate.skill_by_biome.keys())))) if hasattr(self, "_n_zones") else []),
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m mal_data_climate.ml.skill_gate",
        description="Gate de skill por bioma con kill switch.",
    )
    parser.add_argument("--demo", action="store_true", help="ejecuta con datos sintéticos")
    args = parser.parse_args(argv)

    if args.demo:
        rng = np.random.default_rng(42)
        n = 360  # 30 años mensuales
        biomes = ["guinean", "sudan", "guinea", "sahel"]

        # Simular datos con un bioma malo
        true_biomes = np.array([biomes[i % 4] for i in range(n)])
        biomes_arr = np.array([biomes.index(b) for b in true_biomes])

        # Observaciones y predicciones
        observations = rng.normal(50, 20, n)
        predictions = observations.copy()

        # Bioma 'sahel' tiene predicciones malas
        sah_mask = biomes_arr == 3
        predictions[sah_mask] = rng.normal(80, 30, sah_mask.sum())

        # Configurar y evaluar gate
        mgr = SkillGateManager(biomes, crps_threshold=15.0)
        mgr.setup()
        mgr.evaluate(predictions, observations, biomes_arr)

        status = mgr.get_status()
        print(f"Gate degraded: {status['degraded']}")
        print(f"Fallback: {status['fallback']}")
        print(f"Skill map: {status['skill_map']}")
        print(f"Skill by biome: {status['skill_by_biome']}")
        print(f"Kill switch active: {status['kill_switch_active']}")

        return 0
    else:
        print("uso: --demo para datos sintéticos")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
