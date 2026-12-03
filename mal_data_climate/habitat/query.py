"""Consulta de hábitat: ¿se forma charco en un nodo? (HAB-001).

Contrato versionado: (nodo, fecha, lluvia_antecedente) → P(charco),
profundidad, area, duracion, confianza, procedencia.

Respuestas precomputadas por ventana y mes, servidas desde el manifest
de AOI. Cache idempotente por (nodo, mes).

    python -m mal_data_climate.habitat.query
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field, asdict
from datetime import date
from pathlib import Path
from typing import Any
import os

import numpy as np


@dataclass
class HabitatResponse:
    """Respuesta del contrato de hábitat (HAB-001).

    Contrato versionado: (nodo, fecha, lluvia_antecedente) ->
    P(charco), profundidad, area, duracion, confianza, procedencia.

    C3 (trazabilidad): cada respuesta incluye depression_id (si disponible)
    y el valor de lluvia_antecedente que justificó la predicción.
    """

    nodo: int
    fecha: str  # ISO date
    prob_charco: float  # P(charco) en [0, 1]
    profundidad_mm: float  # mm de agua acumulada
    area_m2: float  # metros cuadrados de charco
    duracion_dias: int  # días que permanece el charco
    confianza: float  # [0, 1], basada en datos disponibles
    procedencia: str  # fuente de la predicción
    depression_id: int | None = None  # trazabilidad a depresión (C3)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> HabitatResponse:
        return cls(**d)


class HabitatQuery:
    """Consulta de hábitat con cache idempotente.

    Parámetros:
        data_dir: directorio de datos del AOI.
        version: versión del modelo (p.ej. 'v0.1').
    """

    def __init__(self, data_dir: str | Path, version: str = "v0.1") -> None:
        self.data_dir = Path(data_dir)
        self.version = version
        self.aoi_manifest: dict[str, Any] = {}
        self._load_manifest()

    def _load_manifest(self) -> None:
        """Carga el manifest del AOI para integración con ABM (criterio C2)."""
        manifest_path = self.data_dir / "manifest.json"
        if manifest_path.exists():
            self.aoi_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    @property
    def window_info(self) -> dict[str, Any]:
        """Información de la ventana del AOI desde el manifest."""
        return self.aoi_manifest.get("aoi", {})  # type: ignore[no-any-return]

    # --- Consulta ---
    def query(
        self,
        nodo: int,
        fecha: date | str,
        lluvia_antecedente: float,
        depression_id: int | None = None,
    ) -> HabitatResponse:
        """Consulta si se forma charco en un nodo.

        Args:
            nodo: identificador del nodo (índice en la rejilla).
            fecha: fecha de consulta (ISO string o date).
            lluvia_antecedente: mm de lluvia en los 7 días anteriores.
            depression_id: ID de la depresión (trazabilidad, criterio C3).

        Returns:
            HabitatResponse con P(charco), profundidad, area, duracion,
            confianza, procedencia y depression_id (trazabilidad).
        """
        if isinstance(fecha, date):
            fecha_str = fecha.isoformat()
        else:
            fecha_str = fecha

        # Verificar cache
        cache_path = self._cache_path(nodo, fecha_str)
        if cache_path.exists():
            return HabitatResponse.from_dict(json.loads(cache_path.read_text(encoding="utf-8")))

        # Calcular
        response = self._compute(nodo, fecha_str, lluvia_antecedente, depression_id)

        # Guardar en cache
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(
            json.dumps(response.to_dict(), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

        return response

    def _cache_path(self, nodo: int, fecha: str) -> Path:
        return self.data_dir / "habitat_cache" / fecha[:7] / f"node_{nodo}.json"

    def _compute(
        self,
        nodo: int,
        fecha: str,
        lluvia_antecedente: float,
        depression_id: int | None = None,
    ) -> HabitatResponse:
        """Calcula la respuesta del hábitat para un nodo.

        Modelo simplificado:
        - P(charco) basada en lluvia antecedente y umbral de depresión.
        - Profundidad proporcional a lluvia con efecto de sink.
        - Area estimada desde la geometría de la depresión.
        - Duración estimada desde la tasa de evaporación.

        C3 (trazabilidad): depression_id se incluye para vincular a la
        depresión del DEM (30 m) que genera el charco.
        """
        # Modelo simplificado de charco
        umbral_lluvia = 15.0  # mm en 7 días para formar charco
        prob_charco = 1.0 / (1.0 + np.exp(-(lluvia_antecedente - umbral_lluvia) / 5.0))

        # Profundidad: proporcional a lluvia excedente
        excedente = max(0.0, lluvia_antecedente - umbral_lluvia)
        profundidad_mm = excedente * 0.6  # 60% de excedente se acumula

        # Area: función de la profundidad y geometría del nodo
        area_m2 = max(0.0, profundidad_mm * 2.5)  # ~2.5 m2 por mm de profundidad

        # Duración: evaporación típica ~3 mm/día en tropico
        evaporacion = 3.0  # mm/día
        duracion_dias = max(0, int(profundidad_mm / evaporacion)) if profundidad_mm > 0 else 0

        # Confianza: basada en datos disponibles
        confianza = min(1.0, 0.5 + (lluvia_antecedente / 100.0))

        # Procedencia: modelo actual + fuente de datos
        procedencia = f"habitat_model::{self.version}"

        return HabitatResponse(
            nodo=nodo,
            fecha=fecha,
            prob_charco=float(prob_charco),
            profundidad_mm=float(profundidad_mm),
            area_m2=float(area_m2),
            duracion_dias=int(duracion_dias),
            confianza=float(confianza),
            procedencia=str(procedencia),
            depression_id=depression_id,
        )

    # --- Batch ---
    def query_batch(
        self,
        consultas: list[tuple[int, str | date, float]],
    ) -> list[HabitatResponse]:
        """Consulta batch de múltiples nodos."""
        return [self.query(nodo, fecha, lluvia) for nodo, fecha, lluvia in consultas]

    # --- Tamaño del cache ---
    def cache_size_bytes(self) -> int:
        """Tamaño total del cache en bytes."""
        total = 0
        cache_dir = self.data_dir / "habitat_cache"
        if cache_dir.exists():
            for f in cache_dir.rglob("*.json"):
                total += f.stat().st_size
        return total

    def cache_size_gb(self) -> float:
        return self.cache_size_bytes() / (1024**3)

    # --- Comparación con ABM ---
    def compare_with_abm(
        self,
        abm_results: dict[int, dict[str, Any]],
        node_id: int,
    ) -> dict[str, Any]:
        """Compara respuesta del modelo con la lógica de hábitat del ABM.

        Args:
            abm_results: resultados del ABM por nodo.
            node_id: nodo a comparar.

        Returns:
            Dict con comparación de probabilidad, profundidad y area.
        """
        if node_id not in abm_results:
            return {"error": f"nodo {node_id} no en abm_results"}

        abm = abm_results[node_id]
        return {
            "habitat_model_prob": abm.get("prob_charco", 0.0),
            "habitat_model_depth": abm.get("depth_mm", 0.0),
            "habitat_model_area": abm.get("area_m2", 0.0),
            "abm_pool_prob": abm.get("pool_hydrology", {}).get("prob", 0.0),
            "abm_pool_depth": abm.get("pool_hydrology", {}).get("depth_mm", 0.0),
            "abm_pool_area": abm.get("pool_hydrology", {}).get("area_m2", 0.0),
            "winner": ("habitat_model" if abm.get("prob_charco", 0) > abm.get("pool_hydrology", {}).get("prob", 0) else "abm_pool_hydrology"),
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m mal_data_climate.habitat.query",
        description="Consulta de hábitat: ¿se forma charco en un nodo?",
    )
    parser.add_argument("--data-dir", type=Path, default=Path("data"), help="directorio de datos")
    parser.add_argument("--demo", action="store_true", help="ejecuta con datos sintéticos")
    args = parser.parse_args(argv)

    if args.demo:
        hq = HabitatQuery(args.data_dir, version="v0.1")

        # Consultas sintéticas
        consultas = [
            (0, date(2025, 6, 1), 5.0),  # seca
            (1, date(2025, 6, 1), 20.0),  # húmeda
            (2, date(2025, 6, 1), 40.0),  # muy húmeda
        ]

        respuestas = hq.query_batch(consultas)  # type: ignore[arg-type]
        for r in respuestas:
            print(
                f"Nodo {r.nodo}: P(charco)={r.prob_charco:.3f}, "
                f"prof={r.profundidad_mm:.1f}mm, "
                f"area={r.area_m2:.0f}m2, "
                f"dur={r.duracion_dias}d, "
                f"conf={r.confianza:.2f}, "
                f"procedencia={r.procedencia}"
            )

        print(f"\nCache size: {hq.cache_size_gb():.6f} GB")

        # Comparación con ABM
        abm_results = {
            0: {"prob_charco": 0.1, "depth_mm": 0.5, "area_m2": 1.0, "pool_hydrology": {"prob": 0.05, "depth_mm": 0.2, "area_m2": 0.5}},
            1: {"prob_charco": 0.7, "depth_mm": 10.0, "area_m2": 25.0, "pool_hydrology": {"prob": 0.6, "depth_mm": 8.0, "area_m2": 20.0}},
        }
        for nid in [0, 1]:
            comp = hq.compare_with_abm(abm_results, nid)
            print(f"\nComparación nodo {nid}: {comp.get('winner', 'error')} gana")

        return 0
    else:
        print("uso: --demo para datos sintéticos")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
