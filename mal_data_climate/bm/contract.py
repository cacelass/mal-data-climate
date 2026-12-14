"""Contrato de la frontera Python ↔ BM (BM-001).

El BM (simulador/visualizador, hoy sin binario C++ en este entorno) consume
una `BmInput` y devuelve una `BmOutput`. Python prepara la entrada y analiza
la salida; el BM solo simula/visualiza. Ver `docs/references/10-bm-frontera.md`.

La versión del contrato es `SCHEMA_VERSION`: cualquier cambio incompatible
de campos/validaciones debe subirla, y un motor que reciba otra versión debe
rechazarla (ver `BmInput.__post_init__`).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

import numpy as np
from numpy.typing import NDArray

SCHEMA_VERSION = "1.0.0"

_ROW_SUM_ATOL = 1e-6


@dataclass(frozen=True, eq=False)
class BmInput:
    """Entrada del BM.

    transition_matrix: (n_states, n_states) estocástica por filas: cada fila
        suma 1 y representa P(siguiente=j | actual=i).
    initial_state: (n_states,) conteos iniciales no negativos (enteros).
    parameters: parámetros libres del experimento (valores finitos).
    seed: semilla del generador aleatorio (>= 0). Misma semilla + misma
        entrada ⇒ misma salida, en el stub y debe serlo en el binario real.
    n_steps: pasos a simular (>= 0). La trayectoria tiene n_steps+1 filas.
    """

    transition_matrix: NDArray[np.float64]
    initial_state: NDArray[np.int64]
    parameters: dict[str, float] = field(default_factory=dict)
    seed: int = 0
    n_steps: int = 1
    schema_version: str = SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError(f"schema_version no soportada: {self.schema_version!r} (esperada {SCHEMA_VERSION!r})")
        matrix = np.array(self.transition_matrix, dtype=np.float64, copy=True)
        if matrix.ndim != 2 or matrix.shape[0] != matrix.shape[1] or matrix.shape[0] == 0:
            raise ValueError(f"transition_matrix debe ser cuadrada (n, n) con n>=1; forma={matrix.shape}")
        if not np.all(np.isfinite(matrix)) or np.any(matrix < 0.0):
            raise ValueError("transition_matrix debe tener valores finitos y >= 0")
        row_sums = matrix.sum(axis=1)
        if not np.allclose(row_sums, 1.0, atol=_ROW_SUM_ATOL, rtol=0.0):
            raise ValueError(f"transition_matrix debe ser estocástica por filas (suma 1); sumas={row_sums}")

        raw_initial = np.asarray(self.initial_state, dtype=np.float64)
        if raw_initial.ndim != 1 or raw_initial.shape[0] != matrix.shape[0]:
            raise ValueError(f"initial_state debe tener forma ({matrix.shape[0]},); forma={raw_initial.shape}")
        if not np.all(np.isfinite(raw_initial)) or np.any(raw_initial < 0.0):
            raise ValueError("initial_state debe tener valores finitos y >= 0")
        if not np.all(raw_initial == np.floor(raw_initial)):
            raise ValueError("initial_state debe contener conteos enteros")
        initial = raw_initial.astype(np.int64)

        params = {str(k): float(v) for k, v in self.parameters.items()}
        if not all(np.isfinite(v) for v in params.values()):
            raise ValueError("parameters debe contener solo valores finitos")

        if self.seed < 0:
            raise ValueError(f"seed debe ser >= 0; seed={self.seed}")
        if self.n_steps < 0:
            raise ValueError(f"n_steps debe ser >= 0; n_steps={self.n_steps}")

        object.__setattr__(self, "transition_matrix", matrix)
        object.__setattr__(self, "initial_state", initial)
        object.__setattr__(self, "parameters", params)

    @property
    def n_states(self) -> int:
        """Número de estados de la cadena de Markov."""
        return int(self.transition_matrix.shape[0])

    @property
    def initial_total(self) -> int:
        """Total de individuos al inicio (se conserva en toda la trayectoria)."""
        return int(self.initial_state.sum())


@dataclass(frozen=True, eq=False)
class BmOutput:
    """Salida del BM.

    trajectories: (n_steps+1, n_states) conteos por paso; la fila 0 es el
        estado inicial y la última es `final_state`.
    frames: opcional, (n_steps+1, n_states, n_states) conteos por paso de
        transición i→j (fila 0 a ceros: no hay transición antes del paso 0).
        Lo usa la visualización; `None` si el motor no lo produce.
    """

    trajectories: NDArray[np.int64]
    frames: NDArray[np.int64] | None = None
    schema_version: str = SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError(f"schema_version no soportada: {self.schema_version!r}")
        traj = np.array(self.trajectories, dtype=np.int64, copy=True)
        if traj.ndim != 2 or traj.shape[1] == 0:
            raise ValueError(f"trajectories debe ser (n_steps+1, n_states); forma={traj.shape}")
        if np.any(traj < 0):
            raise ValueError("trajectories no puede tener conteos negativos")
        totals = traj.sum(axis=1)
        if not np.all(totals == totals[0]):
            raise ValueError(f"trajectories debe conservar el total por paso; totales={totals}")
        frames = self.frames
        if frames is not None:
            frames_arr = np.array(frames, dtype=np.int64, copy=True)
            expected = (traj.shape[0], traj.shape[1], traj.shape[1])
            if frames_arr.shape != expected:
                raise ValueError(f"frames debe tener forma {expected}; forma={frames_arr.shape}")
            if np.any(frames_arr < 0) or np.any(frames_arr[0] != 0):
                raise ValueError("frames debe ser >= 0 y su paso 0 debe ser cero")
            object.__setattr__(self, "frames", frames_arr)
        object.__setattr__(self, "trajectories", traj)

    @property
    def final_state(self) -> NDArray[np.int64]:
        """Estado en el último paso simulado."""
        last: NDArray[np.int64] = self.trajectories[-1]
        return last

    @property
    def n_steps(self) -> int:
        """Pasos simulados (filas de `trajectories` menos la inicial)."""
        return int(self.trajectories.shape[0] - 1)


def inputs_hash(entrada: BmInput) -> str:
    """Hash reproducible de la entrada (sha256 del payload canónico).

    Incluye la matriz, el estado inicial, la semilla, el nº de pasos y los
    parámetros ordenados. No depende del motor ni del orden del dict.
    """
    meta = json.dumps(
        {
            "schema_version": entrada.schema_version,
            "seed": entrada.seed,
            "n_steps": entrada.n_steps,
            "parameters": entrada.parameters,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    digest = hashlib.sha256()
    digest.update(meta)
    digest.update(np.ascontiguousarray(entrada.transition_matrix, dtype=np.float64).tobytes())
    digest.update(np.ascontiguousarray(entrada.initial_state, dtype=np.int64).tobytes())
    return digest.hexdigest()


def build_manifest(
    entrada: BmInput,
    engine_name: str,
    engine_version: str,
    binary_path: str | None = None,
) -> dict[str, object]:
    """Manifest serializable (JSON) de una ejecución BM.

    Registra la versión del contrato, la versión del motor, la ruta del
    binario si la hay y el hash de la entrada: repetir la construcción con
    la misma entrada y motor da el mismo dict.
    """
    return {
        "schema_version": entrada.schema_version,
        "engine": {"name": engine_name, "version": engine_version, "binary": binary_path},
        "inputs": {
            "hash": inputs_hash(entrada),
            "seed": entrada.seed,
            "n_steps": entrada.n_steps,
            "n_states": entrada.n_states,
            "initial_total": entrada.initial_total,
            "parameters": dict(sorted(entrada.parameters.items())),
        },
    }
