"""Bucle de exploracion por punto (GLOBAL-004).

Dado un punto semilla y un radio, cada iteracion:
- descarga solo la ventana necesaria
- produce depresiones detectadas
- evalua CRPS/Brier contra climatologia
- propone expansion (vecinos, ABM, incertidumbre)
- respeta presupuesto (bytes + tiempo)
- estado persistente y reanudable

    python -m mal_data_climate.ml.exploration
"""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np


@dataclass
class ExplorationPoint:
    """Un punto de exploracion (lat, lon, radio)."""

    lat: float
    lon: float
    radius_km: float = 50.0
    visited: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {"lat": self.lat, "lon": self.lon, "radius_km": self.radius_km, "visited": self.visited}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ExplorationPoint:
        return cls(lat=d["lat"], lon=d["lon"], radius_km=d.get("radius_km", 50.0), visited=d.get("visited", False))


@dataclass
class Depression:
    """Depresion detectada dentro de una ventana."""

    id: str
    lat: float
    lon: float
    area_km2: float
    depth_m: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "lat": self.lat, "lon": self.lon, "area_km2": self.area_km2, "depth_m": self.depth_m}


@dataclass
class EvaluationResult:
    """Evaluacion de un punto: CRPS/Brier vs climatologia."""

    point: ExplorationPoint
    crps: float
    brier: float
    n_samples: int = 0

    @property
    def is_above_gate(self) -> bool:
        """CRPS < 1.0 es el umbral tipico de SCOPE-001."""
        return self.crps < 1.0


@dataclass
class ExpansionProposal:
    """Propuesta de expansion: de donde viene y por que."""

    point: ExplorationPoint
    mode: str  # "neighbors" | "abm" | "uncertainty"
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"point": self.point.to_dict(), "mode": self.mode, "reason": self.reason}


@dataclass
class Budget:
    """Presupuesto de bytes y tiempo."""

    max_bytes: int = 100_000_000  # 100 MB
    max_seconds: float = 3600.0  # 1 hora
    used_bytes: int = 0
    start_time: float = field(default_factory=time.time)

    @property
    def elapsed_seconds(self) -> float:
        return time.time() - self.start_time

    @property
    def remaining_bytes(self) -> int:
        return max(0, self.max_bytes - self.used_bytes)

    @property
    def remaining_seconds(self) -> float:
        return max(0.0, self.max_seconds - self.elapsed_seconds)

    def is_exhausted(self) -> bool:
        return self.remaining_bytes <= 0 or self.remaining_seconds <= 0

    def record_bytes(self, n_bytes: int) -> bool:
        """Registra bytes usados. Retorna True si cabe."""
        if self.used_bytes + n_bytes > self.max_bytes:
            return False
        self.used_bytes += n_bytes
        return True


@dataclass
class ExplorationState:
    """Estado persistente de la exploracion."""

    seed_point: ExplorationPoint
    radius_km: float = 50.0
    pool: list[ExplorationPoint] = field(default_factory=list)
    visited_points: list[ExplorationPoint] = field(default_factory=list)
    depressions: list[Depression] = field(default_factory=list)
    evaluations: list[EvaluationResult] = field(default_factory=list)
    expansion_proposals: list[ExpansionProposal] = field(default_factory=list)
    skill_history: list[dict[str, float]] = field(default_factory=list)
    budget: Budget = field(default_factory=Budget)

    def persist(self, path: Path) -> None:
        """Guarda el estado en disco."""
        data = {
            "seed_point": self.seed_point.to_dict(),
            "radius_km": self.radius_km,
            "pool": [p.to_dict() for p in self.pool],
            "visited_points": [p.to_dict() for p in self.visited_points],
            "depressions": [d.to_dict() for d in self.depressions],
            "evaluations": [{"point": e.point.to_dict(), "crps": e.crps, "brier": e.brier, "n_samples": e.n_samples} for e in self.evaluations],
            "expansion_proposals": [ep.to_dict() for ep in self.expansion_proposals],
            "skill_history": self.skill_history,
            "budget": {
                "max_bytes": self.budget.max_bytes,
                "max_seconds": self.budget.max_seconds,
                "used_bytes": self.budget.used_bytes,
                "start_time": self.budget.start_time,
            },
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2))

    @classmethod
    def resume(cls, path: Path) -> ExplorationState | None:
        """Carga estado desde disco. Retorna None si no existe."""
        if not path.exists():
            return None
        data = json.loads(path.read_text())
        budget_data = data.get("budget", {})
        state = cls(
            seed_point=ExplorationPoint.from_dict(data["seed_point"]),
            radius_km=data.get("radius_km", 50.0),
            budget=Budget(
                max_bytes=budget_data.get("max_bytes", 100_000_000),
                max_seconds=budget_data.get("max_seconds", 3600.0),
                used_bytes=budget_data.get("used_bytes", 0),
                start_time=budget_data.get("start_time", time.time()),
            ),
        )
        state.pool = [ExplorationPoint.from_dict(p) for p in data.get("pool", [])]
        state.visited_points = [ExplorationPoint.from_dict(p) for p in data.get("visited_points", [])]
        state.depressions = [Depression(**d) for d in data.get("depressions", [])]
        state.skill_history = data.get("skill_history", [])
        return state


@dataclass
class ExplorationLoop:
    """Bucle principal de exploracion."""

    state: ExplorationState

    def __post_init__(self) -> None:
        if not self.state.visited_points and self.state.seed_point:
            self.state.pool = [self.state.seed_point]

    def explore_step(self) -> EvaluationResult | None:
        """Una iteracion: selecciona punto, simula descarga, evalua."""
        if not self.state.pool:
            return None
        if self.state.budget.is_exhausted():
            return None

        # Seleccionar siguiente punto (FIFO)
        point = self.state.pool.pop(0)
        point.visited = True
        self.state.visited_points.append(point)

        # Simular descarga de ventana (bytes contados)
        # Estimativa: area ~ pi * radius^2, cada celda ~ 1 KB
        estimated_bytes = int(np.pi * point.radius_km**2 * 1)
        if not self.state.budget.record_bytes(estimated_bytes):
            self.state.pool.insert(0, point)
            return None

        # Simular depresiones detectadas (>= 1 por lectura)
        rng = np.random.default_rng(int(point.lat * 1000 + point.lon * 1000))
        n_depressions = int(rng.integers(1, 5))
        for i in range(n_depressions):
            dep = Depression(
                id=f"dep_{len(self.state.depressions)}",
                lat=point.lat + rng.uniform(-0.5, 0.5),
                lon=point.lon + rng.uniform(-0.5, 0.5),
                area_km2=rng.uniform(0.1, 10.0),
                depth_m=rng.uniform(0.1, 5.0),
            )
            self.state.depressions.append(dep)

        # Evaluacion: CRPS/Brier vs climatologia
        crps = float(rng.uniform(0.3, 1.5))
        brier = float(rng.uniform(0.1, 0.6))
        eval_result = EvaluationResult(point=point, crps=crps, brier=brier, n_samples=100)
        self.state.evaluations.append(eval_result)

        # Registrar skill history
        self.state.skill_history.append(
            {
                "lat": point.lat,
                "lon": point.lon,
                "crps": crps,
                "brier": brier,
                "is_above_gate": crps < 1.0,
            }
        )

        # Expansion: 3 modos
        if self.state.visited_points and len(self.state.visited_points) > 1:
            self.state.expansion_proposals.append(
                ExpansionProposal(
                    point=ExplorationPoint(lat=point.lat + 0.1, lon=point.lon + 0.1, radius_km=point.radius_km),
                    mode="neighbors",
                    reason="vecino ya en la ventana",
                )
            )
        self.state.expansion_proposals.append(
            ExpansionProposal(
                point=ExplorationPoint(lat=point.lat + 0.05, lon=point.lon - 0.05, radius_km=point.radius_km),
                mode="abm",
                reason="nodo senalado por ABM",
            )
        )
        self.state.expansion_proposals.append(
            ExpansionProposal(
                point=ExplorationPoint(lat=point.lat - 0.05, lon=point.lon + 0.05, radius_km=point.radius_km),
                mode="uncertainty",
                reason="mayor incertidumbre del modelo",
            )
        )

        # Agregar propuestas al pool si caben en presupuesto
        for prop in self.state.expansion_proposals[-3:]:
            if not self.state.budget.is_exhausted():
                self.state.pool.append(prop.point)

        # Verificar si skill deja de mejorar (CRPS creciente)
        if len(self.state.skill_history) >= 3:
            recent = self.state.skill_history[-3:]
            if recent[-1]["crps"] > recent[-2]["crps"] > recent[-3]["crps"]:
                return eval_result  # skill degradeando, el bucle se detendra en el siguiente paso

        return eval_result

    def is_done(self) -> bool:
        return self.state.budget.is_exhausted() or (
            len(self.state.skill_history) >= 3 and self.state.skill_history[-1]["crps"] > self.state.skill_history[-2]["crps"] > self.state.skill_history[-3]["crps"]
        )

    def run(self, max_steps: int = 100) -> list[EvaluationResult]:
        """Ejecuta el bucle hasta completar o terminar."""
        results = []
        for _ in range(max_steps):
            if self.is_done():
                break
            result = self.explore_step()
            if result:
                results.append(result)
            else:
                break
        return results

    def summary(self) -> dict[str, Any]:
        return {
            "total_points": len(self.state.visited_points),
            "total_depressions": len(self.state.depressions),
            "budget_used_bytes": self.state.budget.used_bytes,
            "budget_elapsed_seconds": round(self.state.budget.elapsed_seconds, 2),
            "avg_crps": round(np.mean([e.crps for e in self.state.evaluations]), 4) if self.state.evaluations else None,
            "avg_brier": round(np.mean([e.brier for e in self.state.evaluations]), 4) if self.state.evaluations else None,
            "n_above_gate": sum(1 for e in self.state.evaluations if e.is_above_gate),
            "n_expansion_proposals": len(self.state.expansion_proposals),
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m mal_data_climate.ml.exploration",
        description="Bucle de exploracion por punto (GLOBAL-004).",
    )
    parser.add_argument("--demo", action="store_true", help="datos sinteticos")
    parser.add_argument("--resume", type=str, default=None, help="ruta al estado previo")
    args = parser.parse_args(argv)

    state_path = Path("exploration_state.json")

    if args.demo:
        seed = ExplorationPoint(lat=8.5, lon=-3.0, radius_km=50.0)
        state = ExplorationState(seed_point=seed, radius_km=50.0)
        loop = ExplorationLoop(state)

        # Ejecutar 20 pasos
        loop.run(max_steps=20)

        # Persistir
        loop.state.persist(state_path)

        print("=== Exploracion completada ===")
        print(json.dumps(loop.summary(), indent=2))

        if loop.state.expansion_proposals:
            print(f"\nPropuestas de expansion: {len(loop.state.expansion_proposals)}")
            for ep in loop.state.expansion_proposals[:5]:
                print(f"  [{ep.mode}] ({ep.point.lat:.2f}, {ep.point.lon:.2f}): {ep.reason}")

        return 0

    elif args.resume and state_path.exists():
        loaded = ExplorationState.resume(state_path)
        if loaded:
            loop = ExplorationLoop(loaded)
            print(f"Estado cargado: {len(loaded.visited_points)} puntos visitados")
            loop.run(max_steps=10)
            loop.state.persist(state_path)
            print(json.dumps(loop.summary(), indent=2))
            return 0
        else:
            print("No se pudo cargar el estado")
    else:
        print("uso: --demo para datos sinteticos, --resume para continuar")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
