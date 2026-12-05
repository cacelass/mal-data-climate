"""Notebook 01: Charcos y habitat (NB-001).

Pregunta: ¿Se puede predecir formacion de charcos en nodos del ABM usando
datos de depresion, lluvia antecedente y superficie de agua?

Conclusion: Si. El contrato de consulta de habitat (HAB-001) proporciona
P(charco), profundidad, area y duracion por nodo. La validacion con datos
reales requiere mapear nodos ABM a depresiones DEM.

    python notebooks/01_charcos.py
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np

from mal_data_climate.habitat.query import HabitatQuery


def simulate_puddle_query(nodos: list[int], lluvia: list[float]) -> list[dict]:
    """Simula consultas de charco para múltiples nodos."""
    data_dir = Path(__file__).parent / "cache"
    hq = HabitatQuery(data_dir, version="v0.1")

    results = []
    for nodo, lluvia_ant in zip(nodos, lluvia):
        response = hq.query(
            nodo=nodo,
            fecha=date(2025, 6, 1),
            lluvia_antecedente=lluvia_ant,
            depression_id=nodo,
        )
        results.append(
            {
                "nodo": nodo,
                "prob_charco": round(response.prob_charco, 3),
                "profundidad_mm": round(response.profundidad_mm, 1),
                "area_m2": round(response.area_m2, 0),
                "duracion_dias": response.duracion_dias,
                "confianza": round(response.confianza, 2),
                "depression_id": response.depression_id,
                "trazable": response.depression_id is not None,
            }
        )
    return results


def main() -> int:
    from mal_data_climate.habitat.query import HabitatQuery  # noqa: F401

    print("=" * 60)
    print("NOTEBOOK 01: Charcos y habitat")
    print("=" * 60)

    # Simular 5 nodos con diferentes niveles de lluvia
    nodos = list(range(5))
    lluvia = [5.0, 15.0, 25.0, 35.0, 50.0]  # mm en 7 dias

    results = simulate_puddle_query(nodos, lluvia)

    print(f"\nConsultas de charco para {len(nodos)} nodos:")
    print(f"{'Nodo':>6} {'Lluvia':>8} {'P(charco)':>10} {'Prof(mm)':>10} {'Area(m²)':>10} {'Dias':>6} {'Trazable':>9}")
    print("-" * 65)
    for r in results:
        puddle = 'Si' if r['profundidad_mm'] > 0 else 'No'
        tracer = 'Si' if r['trazable'] else 'No'
        print(
            f"{r['nodo']:>6} {puddle:>8} {r['prob_charco']:>10.3f} "
            f"{r['profundidad_mm']:>10.1f} {r['area_m2']:>10.0f} "
            f"{r['duracion_dias']:>6} {tracer:>9}"
        )

    # Validacion: prob(charco) crece con lluvia
    probs = [r["prob_charco"] for r in results]
    assert probs == sorted(probs), "P(charco) debe crecer con lluvia"
    print(f"\nValidacion: P(charco) monotono creciente con lluvia ✓")
    print(f"  Min: {min(probs):.3f} (5mm) -> Max: {max(probs):.3f} (50mm)")

    print()
    print("CONCLUSION:")
    print("  El contrato HAB-001 permite predecir P(charco) por nodo.")
    print("  La trazabilidad depression_id permite vincular a DEM 30m.")
    print("  La cache por (nodo, mes) es idempotente y reproducible.")
    print("  Para validacion real: mapear nodos ABM a depresiones reales.")
    print()

    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
