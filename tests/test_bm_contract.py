"""Tests del contrato BM (BM-001): stub determinista, formas/rangos, manifest.

Todo es sintético y offline. El test de humo stub-vs-real se SALTA (SKIP)
si no hay binario BM: en este entorno no existe ni binario ni fuente C++,
y nunca se finge su éxito.
"""

from __future__ import annotations

import json
import os

import numpy as np
import pytest

from mal_data_climate.bm import (
    SCHEMA_VERSION,
    StubBmEngine,
    build_manifest,
    find_bm_binary,
    inputs_hash,
    run_bm,
)
from mal_data_climate.bm.contract import BmInput, BmOutput


def _entrada(**overrides: object) -> BmInput:
    kwargs: dict[str, object] = {
        "transition_matrix": np.array([[0.9, 0.1], [0.2, 0.8]], dtype=np.float64),
        "initial_state": np.array([100, 900], dtype=np.int64),
        "parameters": {"alpha": 0.5},
        "seed": 42,
        "n_steps": 5,
    }
    kwargs.update(overrides)
    return BmInput(**kwargs)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Criterio 2: stub determinista (misma semilla = mismo resultado)
# ---------------------------------------------------------------------------


class TestStubDeterminista:
    def test_misma_semilla_mismo_resultado(self):
        salida_a = run_bm(StubBmEngine(), _entrada())
        salida_b = run_bm(StubBmEngine(), _entrada())
        np.testing.assert_array_equal(salida_a.trajectories, salida_b.trajectories)
        np.testing.assert_array_equal(salida_a.frames, salida_b.frames)

    def test_conserva_el_total_y_arranca_del_inicial(self):
        entrada = _entrada()
        salida = run_bm(StubBmEngine(), entrada)
        assert salida.trajectories.shape == (entrada.n_steps + 1, entrada.n_states)
        np.testing.assert_array_equal(salida.trajectories[0], entrada.initial_state)
        np.testing.assert_array_equal(salida.final_state, salida.trajectories[-1])
        assert (salida.trajectories.sum(axis=1) == entrada.initial_total).all()
        assert (salida.trajectories >= 0).all()

    def test_frames_son_conteos_de_transicion(self):
        salida = run_bm(StubBmEngine(), _entrada())
        assert salida.frames is not None
        assert salida.frames.shape == (6, 2, 2)
        assert (salida.frames[0] == 0).all()
        # Cada frame basta para pasar de un paso al siguiente.
        for step in range(1, salida.frames.shape[0]):
            np.testing.assert_array_equal(salida.frames[step].sum(axis=1), salida.trajectories[step - 1])
            np.testing.assert_array_equal(salida.frames[step].sum(axis=0), salida.trajectories[step])


# ---------------------------------------------------------------------------
# Criterio 1: contrato de formas y rangos
# ---------------------------------------------------------------------------


class TestContrato:
    def test_version_en_entrada_y_salida(self):
        assert _entrada().schema_version == SCHEMA_VERSION
        assert run_bm(StubBmEngine(), _entrada()).schema_version == SCHEMA_VERSION

    @pytest.mark.parametrize(
        "overrides",
        [
            {"transition_matrix": np.array([[0.9, 0.2], [0.2, 0.8]])},  # fila no suma 1
            {"transition_matrix": np.array([[1.1, -0.1], [0.2, 0.8]])},  # negativo
            {"transition_matrix": np.zeros((2, 3))},  # no cuadrada
            {"initial_state": np.array([100], dtype=np.int64)},  # longitud ≠ n_states
            {"initial_state": np.array([100, -1], dtype=np.int64)},  # negativo
            {"initial_state": np.array([100.5, 899.5])},  # no entero
            {"seed": -1},
            {"n_steps": -1},
            {"parameters": {"alpha": float("nan")}},
            {"schema_version": "0.0.0"},
        ],
    )
    def test_entrada_invalida_rechazada(self, overrides: dict[str, object]):
        with pytest.raises(ValueError):
            _entrada(**overrides)

    def test_salida_con_total_no_conservado_rechazada(self):
        with pytest.raises(ValueError):
            BmOutput(trajectories=np.array([[10, 10], [10, 9]], dtype=np.int64))

    def test_cero_pasos_devuelve_solo_el_inicial(self):
        salida = run_bm(StubBmEngine(), _entrada(n_steps=0))
        assert salida.trajectories.shape == (1, 2)
        assert salida.n_steps == 0


# ---------------------------------------------------------------------------
# Criterio 3: manifest reproducible
# ---------------------------------------------------------------------------


class TestManifest:
    def test_reproducible_y_serializable(self):
        entrada = _entrada()
        manifest_a = build_manifest(entrada, "stub", "stub-1.0.0")
        manifest_b = build_manifest(_entrada(), "stub", "stub-1.0.0")
        assert manifest_a == manifest_b
        json.dumps(manifest_a)  # no debe lanzar: dict JSON-serializable
        assert manifest_a["schema_version"] == SCHEMA_VERSION
        assert manifest_a["engine"] == {"name": "stub", "version": "stub-1.0.0", "binary": None}  # type: ignore[comparison-overlap]

    def test_el_hash_cambia_con_la_semilla(self):
        assert inputs_hash(_entrada(seed=1)) != inputs_hash(_entrada(seed=2))
        assert inputs_hash(_entrada()) == inputs_hash(_entrada())


# ---------------------------------------------------------------------------
# Criterio 4: humo stub-vs-real (SKIP honesto sin binario)
# ---------------------------------------------------------------------------

_BM_BINARY = find_bm_binary()


@pytest.mark.skipif(
    _BM_BINARY is None,
    reason="sin binario BM (BM_BINARY sin definir y sin ./bm ni ./build/bm): SKIP honesto, sin fingir éxito",
)
def test_humo_stub_vs_real():
    """Con binario presente: el stub cumple el contrato que el real debe cumplir.

    La comparación numérica stub-vs-real necesita el motor real (feature BM
    posterior): aquí solo se verifica que el binario existe/ejecutable y que
    el stub produce la salida contractual de referencia.
    """
    assert _BM_BINARY is not None and _BM_BINARY.is_file()
    assert os.access(_BM_BINARY, os.X_OK)
    salida = run_bm(StubBmEngine(), _entrada())
    assert salida.trajectories.shape == (6, 2)
