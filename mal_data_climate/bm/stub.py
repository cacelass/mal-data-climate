"""Motor BM stub, determinista y sin binario (BM-001).

Evoluciona el estado con la matriz de transición: en cada paso, los
individuos de cada estado i se reparten entre destinos j ~ Multinomial(
P[i]) con un generador sembrado por `BmInput.seed`. Es el sustituto para
tests y desarrollo mientras no exista el binario C++ real; NO es el modelo
científico — solo respeta el contrato y la conservación del total.
"""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

from mal_data_climate.bm.contract import BmInput, BmOutput

STUB_ENGINE_NAME = "stub"
STUB_ENGINE_VERSION = "stub-1.0.0"


class StubBmEngine:
    """Implementa el Protocol `BmEngine` de `runner` sin llamar a ningún binario."""

    name = STUB_ENGINE_NAME
    version = STUB_ENGINE_VERSION

    def run(self, entrada: BmInput) -> BmOutput:
        """Simula `entrada.n_steps` pasos multinomiales desde `entrada.initial_state`."""
        rng = np.random.default_rng(entrada.seed)
        n_states = entrada.n_states
        matrix = entrada.transition_matrix

        trajectories: NDArray[np.int64] = np.zeros((entrada.n_steps + 1, n_states), dtype=np.int64)
        frames: NDArray[np.int64] = np.zeros((entrada.n_steps + 1, n_states, n_states), dtype=np.int64)
        trajectories[0] = entrada.initial_state

        state = entrada.initial_state.copy()
        for step in range(entrada.n_steps):
            nxt = np.zeros(n_states, dtype=np.int64)
            step_frame = np.zeros((n_states, n_states), dtype=np.int64)
            for origin in range(n_states):
                count = int(state[origin])
                if count == 0:
                    continue
                moved = rng.multinomial(count, matrix[origin])
                step_frame[origin] = moved
                nxt += moved
            frames[step + 1] = step_frame
            trajectories[step + 1] = nxt
            state = nxt

        return BmOutput(trajectories=trajectories, frames=frames, schema_version=entrada.schema_version)
