"""Tests del streaming incremental del BM (BM-002).

Sintético y offline. Prueba: incrementalidad real (el consumidor recibe
frames antes del final y el cálculo no se adelanta), equivalencia con el
stub de BM-001, persistencia headless + manifest, y que consumir frames
(«visualizar») no altera el estado final.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray

from mal_data_climate.bm import StubBmEngine, run_bm
from mal_data_climate.bm.contract import BmInput
from mal_data_climate.bm.streaming import (
    BmFrame,
    build_streaming_manifest,
    iter_frames,
    run_headless,
    run_incremental,
)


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


class _CountingStepEngine:
    """Motor con `run_step`: cuenta pasos y prohíbe el `run` en bloque."""

    name = "counting-step"
    version = "test-1"

    def __init__(self) -> None:
        self.run_step_calls = 0
        self.run_calls = 0

    def run(self, entrada: BmInput):  # el incremental no debe llamarlo
        self.run_calls += 1
        raise AssertionError("run() en bloque no debe usarse en modo incremental")

    def run_step(
        self,
        entrada: BmInput,
        state: NDArray[np.int64],
        rng: np.random.Generator,
    ) -> tuple[NDArray[np.int64], NDArray[np.int64]]:
        self.run_step_calls += 1
        n_states = entrada.n_states
        nxt = np.zeros(n_states, dtype=np.int64)
        transition = np.zeros((n_states, n_states), dtype=np.int64)
        for origin in range(n_states):
            count = int(state[origin])
            if count == 0:
                continue
            moved = np.asarray(rng.multinomial(count, entrada.transition_matrix[origin]), dtype=np.int64)
            transition[origin] = moved
            nxt += moved
        return nxt, transition


class _BulkEngine:
    """BmEngine sin `run_step`: solo `run` en bloque, contando llamadas."""

    name = "bulk"
    version = "test-1"

    def __init__(self) -> None:
        self.run_calls = 0

    def run(self, entrada: BmInput):
        self.run_calls += 1
        return StubBmEngine().run(entrada)


# ---------------------------------------------------------------------------
# Criterio 1: incrementalidad real
# ---------------------------------------------------------------------------


class TestIncremental:
    def test_tras_un_next_el_generador_no_se_agota(self):
        entrada = _entrada(n_steps=5)
        generador = iter_frames(StubBmEngine(), entrada)
        primero = next(generador)
        assert primero.step == 0
        segundo = next(generador)
        assert segundo.step == 1
        # Quedan n_steps-1 frames: tras 2 next() aún no se ha consumido todo.
        assert len(list(generador)) == entrada.n_steps - 1

    def test_el_calculo_avanza_solo_al_tirar_del_generador(self):
        motor = _CountingStepEngine()
        entrada = _entrada(n_steps=4)
        generador = iter_frames(motor, entrada)  # type: ignore[arg-type]
        assert motor.run_step_calls == 0

        inicial = next(generador)
        assert inicial.step == 0
        assert motor.run_step_calls == 0  # el paso 0 no consume RNG ni pasos

        assert next(generador).step == 1
        assert motor.run_step_calls == 1  # un next() = un paso, no los 4

        restantes = list(generador)
        assert [f.step for f in restantes] == [2, 3, 4]
        assert motor.run_step_calls == entrada.n_steps
        assert motor.run_calls == 0  # nunca se cayó al `run` en bloque

    def test_callback_recibe_frames_antes_del_final(self):
        entrada = _entrada(n_steps=3)
        vistos: list[int] = []
        progreso: list[tuple[int, int, float]] = []

        def on_frame(frame: BmFrame) -> None:
            vistos.append(frame.step)
            # Estamos dentro del callback: la simulación aún no ha terminado.
            assert frame.step == len(vistos) - 1

        resultado = run_incremental(
            StubBmEngine(),
            entrada,
            on_frame=on_frame,
            on_progress=lambda step, total, t: progreso.append((step, total, t)),
        )
        assert vistos == [0, 1, 2, 3]
        assert resultado.frames[-1].step == 3
        assert progreso == [(0, 3, 0.0), (1, 3, 1.0), (2, 3, 2.0), (3, 3, 3.0)]

    def test_motor_en_bloque_solo_calcula_al_pedir_el_paso_1(self):
        motor = _BulkEngine()
        generador = iter_frames(motor, _entrada(n_steps=3))  # type: ignore[arg-type]
        assert next(generador).step == 0
        assert motor.run_calls == 0  # el frame inicial no dispara el bloque
        assert next(generador).step == 1
        assert motor.run_calls == 1
        assert [f.step for f in generador] == [2, 3]
        assert motor.run_calls == 1  # una sola vez para todo el resto


# ---------------------------------------------------------------------------
# Frames: paso, tiempo simulado y equivalencia con el stub (BM-001)
# ---------------------------------------------------------------------------


class TestFrames:
    def test_frames_llevan_paso_tiempo_y_total(self):
        entrada = _entrada(n_steps=4)
        frames = list(iter_frames(StubBmEngine(), entrada, step_duration=0.5))
        assert [f.step for f in frames] == [0, 1, 2, 3, 4]
        assert [f.simulated_time for f in frames] == [0.0, 0.5, 1.0, 1.5, 2.0]
        assert all(f.total == entrada.initial_total for f in frames)
        assert frames[0].transition is not None and (frames[0].transition == 0).all()

    def test_equivalencia_exacta_con_stub_bm001(self):
        entrada = _entrada()
        salida = run_bm(StubBmEngine(), entrada)
        frames = list(iter_frames(StubBmEngine(), entrada))
        np.testing.assert_array_equal(np.array([f.state for f in frames]), salida.trajectories)
        assert salida.frames is not None
        for frame, esperado in zip(frames, salida.frames, strict=True):
            assert frame.transition is not None
            np.testing.assert_array_equal(frame.transition, esperado)

    def test_cero_pasos_emite_solo_el_frame_inicial(self):
        entrada = _entrada(n_steps=0)
        frames = list(iter_frames(StubBmEngine(), entrada))
        assert len(frames) == 1
        assert frames[0].step == 0
        np.testing.assert_array_equal(frames[0].state, entrada.initial_state)
        progreso: list[tuple[int, int, float]] = []
        resultado = run_incremental(StubBmEngine(), entrada, on_progress=lambda s, t, x: progreso.append((s, t, x)))
        assert progreso == [(0, 0, 0.0)]
        np.testing.assert_array_equal(resultado.final_state, entrada.initial_state)

    def test_step_duration_invalido_se_rechaza_sin_tirar_del_generador(self):
        for valor in (-1.0, float("inf"), float("nan")):
            with pytest.raises(ValueError):
                iter_frames(StubBmEngine(), _entrada(), step_duration=valor)

    def test_hash_del_estado_es_el_sha256_de_sus_bytes(self):
        frame = list(iter_frames(StubBmEngine(), _entrada(n_steps=2)))[-1]
        esperado = hashlib.sha256(np.ascontiguousarray(frame.state, dtype=np.int64).tobytes()).hexdigest()
        assert frame.state_hash == esperado
        assert frame.state_hash == frame.state_hash  # estable entre lecturas


# ---------------------------------------------------------------------------
# Criterio 4: consumir frames («visualizar») no altera el resultado
# ---------------------------------------------------------------------------


class TestVisualizacionNoAltera:
    def test_mismo_estado_final_con_y_sin_consumir_frames(self):
        entrada = _entrada()
        referencia = run_bm(StubBmEngine(), entrada)

        sin_consumir = run_incremental(StubBmEngine(), entrada)

        vistos: list[BmFrame] = []
        con_visualizacion = run_incremental(StubBmEngine(), entrada, on_frame=vistos.append)

        desde_generador = list(iter_frames(StubBmEngine(), entrada))

        for resultado in (sin_consumir, con_visualizacion):
            np.testing.assert_array_equal(resultado.final_state, referencia.final_state)
            np.testing.assert_array_equal(resultado.trajectories, referencia.trajectories)
        assert [f.state_hash for f in vistos] == [f.state_hash for f in sin_consumir.frames]
        assert [f.state_hash for f in desde_generador] == [f.state_hash for f in sin_consumir.frames]
        assert con_visualizacion.manifest == sin_consumir.manifest

    def test_abandonar_un_generador_no_contamina_la_siguiente_ejecucion(self):
        entrada = _entrada()
        parcial = iter_frames(StubBmEngine(), entrada)
        next(parcial)
        next(parcial)
        del parcial  # consumo «visual» abandonado a mitad

        np.testing.assert_array_equal(
            run_incremental(StubBmEngine(), entrada).final_state,
            run_bm(StubBmEngine(), entrada).final_state,
        )


# ---------------------------------------------------------------------------
# Criterio 2: manifest serializable
# ---------------------------------------------------------------------------


class TestManifestStreaming:
    def test_manifest_en_memoria_con_hash_por_frame(self):
        entrada = _entrada(n_steps=3)
        frames = list(iter_frames(StubBmEngine(), entrada, step_duration=2.0))
        manifest = build_streaming_manifest(entrada, "stub", "stub-1.0.0", frames)

        json.dumps(manifest)  # serializable: no debe lanzar
        assert manifest["schema_version"] == entrada.schema_version
        assert manifest["engine"] == {"name": "stub", "version": "stub-1.0.0", "binary": None}  # type: ignore[comparison-overlap]
        streaming = manifest["streaming"]  # type: ignore[assignment]
        assert streaming["n_frames"] == 4  # type: ignore[index]
        entradas = streaming["frames"]  # type: ignore[index]
        assert [e["step"] for e in entradas] == [0, 1, 2, 3]  # type: ignore[index]
        assert [e["simulated_time"] for e in entradas] == [0.0, 2.0, 4.0, 6.0]  # type: ignore[index]
        assert [e["path"] for e in entradas] == [None] * 4  # type: ignore[index]
        for entrada_m, frame in zip(entradas, frames, strict=True):  # type: ignore[arg-type]
            assert entrada_m["state_hash"] == frame.state_hash  # type: ignore[index]
            assert entrada_m["total"] == entrada.initial_total  # type: ignore[index]

    def test_rutas_desalineadas_rechazadas(self):
        entrada = _entrada(n_steps=1)
        frames = list(iter_frames(StubBmEngine(), entrada))
        with pytest.raises(ValueError):
            build_streaming_manifest(entrada, "stub", "v", frames, frame_paths=[Path("solo-uno.npz")])


# ---------------------------------------------------------------------------
# Criterio 3: persistencia headless sin GUI
# ---------------------------------------------------------------------------


class TestHeadless:
    def test_run_incremental_persiste_npz_y_manifest(self, tmp_path: Path):
        entrada = _entrada(n_steps=3)
        salida_dir = tmp_path / "frames"
        resultado = run_incremental(StubBmEngine(), entrada, output_dir=salida_dir)

        assert resultado.output_dir == salida_dir
        assert [p.name for p in resultado.frame_paths] == [
            "frame_000000.npz",
            "frame_000001.npz",
            "frame_000002.npz",
            "frame_000003.npz",
        ]
        for path, frame in zip(resultado.frame_paths, resultado.frames, strict=True):
            assert path.is_file()
            with np.load(path) as datos:
                np.testing.assert_array_equal(datos["state"], frame.state)
                assert int(datos["step"]) == frame.step
                assert float(datos["simulated_time"]) == frame.simulated_time
                assert frame.transition is not None
                np.testing.assert_array_equal(datos["transition"], frame.transition)

        entradas = resultado.manifest["streaming"]["frames"]  # type: ignore[index]
        assert [e["path"] for e in entradas] == [str(p) for p in resultado.frame_paths]  # type: ignore[index]
        texto = json.dumps(resultado.manifest)  # serializable también con rutas
        assert salida_dir.name in texto

        manifest_en_disco = json.loads((salida_dir / "manifest.json").read_text(encoding="utf-8"))
        assert manifest_en_disco == resultado.manifest

    def test_run_headless_es_lo_mismo_sin_callbacks(self, tmp_path: Path):
        entrada = _entrada(n_steps=2)
        resultado = run_headless(StubBmEngine(), entrada, tmp_path / "headless")
        assert len(resultado.frame_paths) == 3
        assert all(p.is_file() for p in resultado.frame_paths)
        np.testing.assert_array_equal(resultado.final_state, run_bm(StubBmEngine(), entrada).final_state)

    def test_iter_frames_no_importa_librerias_graficas(self):
        import mal_data_climate.bm.streaming as streaming

        # streaming es stdlib+numpy+contrato BM: ninguna dependencia de dibujo.
        # Se comprueba sobre el código fuente del módulo (el proceso de test
        # puede tener matplotlib cargado por otros motivos).
        assert streaming.__file__ is not None
        codigo = Path(streaming.__file__).read_text(encoding="utf-8")
        for prohibido in ("matplotlib", "tkinter", "PySide", "PyQt", "plotly"):
            assert prohibido not in codigo
