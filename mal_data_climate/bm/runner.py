"""Única frontera Python ↔ BM (BM-001).

Todo el código Python habla con el BM a través de `run_bm(engine, entrada)`;
`engine` es cualquier objeto que cumpla el Protocol `BmEngine` (el stub de
`stub.py` hoy, el motor real sobre el binario C++ cuando exista). Nadie más
en el repo debe construir argv, leer ficheros del BM ni conocer su CLI.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Protocol, runtime_checkable

from mal_data_climate.bm.contract import BmInput, BmOutput


@runtime_checkable
class BmEngine(Protocol):
    """Contrato mínimo de un motor BM ejecutable desde Python."""

    name: str
    version: str

    def run(self, entrada: BmInput) -> BmOutput:
        """Simula `entrada` y devuelve su trayectoria completa."""
        ...


def run_bm(engine: BmEngine, entrada: BmInput) -> BmOutput:
    """Ejecuta el BM a través de `engine` y valida la salida contra la entrada.

    La validación interna de `BmOutput` cubre rangos y conservación; aquí se
    comprueba además que el motor ha simulado exactamente los pasos pedidos.
    """
    salida = engine.run(entrada)
    expected = (entrada.n_steps + 1, entrada.n_states)
    if salida.trajectories.shape != expected:
        raise ValueError(f"el motor devolvió trajectories con forma {salida.trajectories.shape}; se esperaba {expected}")
    if not (salida.trajectories[0] == entrada.initial_state).all():
        raise ValueError("la fila 0 de trajectories debe ser el estado inicial de la entrada")
    return salida


def find_bm_binary() -> Path | None:
    """Busca el binario BM real; devuelve None si no existe (caso actual).

    Orden: variable de entorno `BM_BINARY`, `./bm`, `./build/bm` (relativos
    al directorio de trabajo). Solo devuelve rutas existentes; los tests de
    humo se saltan (SKIP) cuando esto devuelve None — nunca se finge éxito.
    """
    candidates: list[Path] = []
    env_value = os.environ.get("BM_BINARY")
    if env_value:
        candidates.append(Path(env_value))
    candidates.extend([Path.cwd() / "bm", Path.cwd() / "build" / "bm"])
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None
