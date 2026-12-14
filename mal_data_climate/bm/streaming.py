"""Emisión incremental de frames del BM (BM-002).

`StubBmEngine` (BM-001) solo expone `run(entrada) -> BmOutput` completo:
no tiene paso a paso. Este módulo implementa un driver incremental sobre
el mismo contrato —misma lógica multinomial por semilla y mismo orden de
consumo del RNG que `stub.py`, sin modificarlo— y lo expone como
generador (`iter_frames`) y como ejecución con callbacks
(`run_incremental`). Así, el consumidor Python (visualización incluida)
recibe cada frame en cuanto se produce un paso, sin esperar al final.

Para el binario real bastará que el motor exponga `run_step` (ver
`StepBmEngine`): es el único método nuevo que exige el modo incremental.
Un motor `BmEngine` sin `run_step` y distinto del stub se ejecuta en
bloque solo al pedir el segundo frame (fallback documentado), y sus
frames se entregan después uno a uno.

Modo headless: `run_incremental(..., output_dir=...)` (o el envoltorio
`run_headless`) persiste cada frame como `.npz` y el manifest como JSON,
sin ventanas ni dependencias gráficas. La «visualización» es consumo por
generador/callback: ver un frame nunca alimenta la simulación, así que
el estado final es el mismo se consuman frames o no (determinismo por
semilla de BM-001).

Ver `docs/references/13-bm-incremental.md`.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable

import numpy as np
from numpy.typing import NDArray

from mal_data_climate.bm.contract import BmInput, build_manifest
from mal_data_climate.bm.runner import BmEngine, run_bm
from mal_data_climate.bm.stub import StubBmEngine

__all__ = [
    "BmFrame",
    "FrameCallback",
    "ProgressCallback",
    "StepBmEngine",
    "StreamingRun",
    "build_streaming_manifest",
    "hash_state",
    "iter_frames",
    "persist_frame",
    "persist_frames",
    "run_headless",
    "run_incremental",
]

FrameCallback = Callable[["BmFrame"], None]
ProgressCallback = Callable[[int, int, float], None]
"""(pasos completados, pasos totales, tiempo simulado) tras cada frame."""


def hash_state(state: NDArray[np.int64]) -> str:
    """Hash sha256 del estado: los bytes int64 contiguos de `state`."""
    arr = np.ascontiguousarray(state, dtype=np.int64)
    return hashlib.sha256(arr.tobytes()).hexdigest()


def _validated_int_array(values: object, name: str) -> NDArray[np.int64]:
    raw = np.asarray(values, dtype=np.float64)
    if not np.all(np.isfinite(raw)) or np.any(raw < 0.0) or not np.all(raw == np.floor(raw)):
        raise ValueError(f"{name} debe contener enteros finitos >= 0")
    return np.array(raw, dtype=np.int64, copy=True)


@dataclass(frozen=True, eq=False)
class BmFrame:
    """Un frame emitido en un paso de la simulación.

    step: índice temporal (0 = estado inicial, sin transición previa).
    simulated_time: `step * step_duration` del driver (sin calendario).
    state: (n_states,) conteos en este paso.
    transition: (n_states, n_states) conteos i→j que producen este
        estado; ceros en el paso 0; `None` si el motor no lo reporta.
    """

    step: int
    simulated_time: float
    state: NDArray[np.int64]
    transition: NDArray[np.int64] | None = None

    def __post_init__(self) -> None:
        if self.step < 0:
            raise ValueError(f"step debe ser >= 0; step={self.step}")
        simulated_time = float(self.simulated_time)
        if not np.isfinite(simulated_time) or simulated_time < 0.0:
            raise ValueError(f"simulated_time debe ser finito y >= 0; valor={simulated_time}")
        state = _validated_int_array(self.state, "state")
        if state.ndim != 1 or state.shape[0] == 0:
            raise ValueError(f"state debe tener forma (n,) con n>=1; forma={state.shape}")
        transition: NDArray[np.int64] | None = None
        if self.transition is not None:
            transition = _validated_int_array(self.transition, "transition")
            if transition.shape != (state.shape[0], state.shape[0]):
                raise ValueError(f"transition debe tener forma {(state.shape[0], state.shape[0])}; forma={transition.shape}")
        object.__setattr__(self, "simulated_time", simulated_time)
        object.__setattr__(self, "state", state)
        object.__setattr__(self, "transition", transition)

    @property
    def total(self) -> int:
        """Total de individuos en este frame (se conserva entre pasos)."""
        return int(self.state.sum())

    @property
    def n_states(self) -> int:
        """Número de estados del frame."""
        return int(self.state.shape[0])

    @property
    def state_hash(self) -> str:
        """sha256 de los bytes int64 del estado (ver `hash_state`)."""
        return hash_state(self.state)


@runtime_checkable
class StepBmEngine(BmEngine, Protocol):
    """Motor incremental: un `BmEngine` más avance de un solo paso.

    Es la propuesta de extensión del Protocol de BM-001 para el binario
    real: `run_step` recibe el estado actual y el RNG del driver y
    devuelve `(siguiente_estado, conteos_i→j)`. No debe mutar `state`.
    """

    def run_step(
        self,
        entrada: BmInput,
        state: NDArray[np.int64],
        rng: np.random.Generator,
    ) -> tuple[NDArray[np.int64], NDArray[np.int64]]:
        """Avanza un paso desde `state` y devuelve (siguiente, transición)."""
        ...


def _validate_step_duration(step_duration: float) -> float:
    duration = float(step_duration)
    if not np.isfinite(duration) or duration < 0.0:
        raise ValueError(f"step_duration debe ser finito y >= 0; valor={duration}")
    return duration


def _multinomial_step(
    rng: np.random.Generator,
    state: NDArray[np.int64],
    matrix: NDArray[np.float64],
) -> tuple[NDArray[np.int64], NDArray[np.int64]]:
    """Un paso multinomial: réplica exacta del bucle de `stub.py`.

    Mismo orden de orígenes (0..n-1), mismos `rng.multinomial` y misma
    omisión de conteos cero: consumir el RNG así produce la misma
    trayectoria que `StubBmEngine.run` paso a paso.
    """
    n_states = int(state.shape[0])
    nxt = np.zeros(n_states, dtype=np.int64)
    transition: NDArray[np.int64] = np.zeros((n_states, n_states), dtype=np.int64)
    for origin in range(n_states):
        count = int(state[origin])
        if count == 0:
            continue
        moved = np.asarray(rng.multinomial(count, matrix[origin]), dtype=np.int64)
        transition[origin] = moved
        nxt += moved
    return nxt, transition


def iter_frames(
    engine: BmEngine,
    entrada: BmInput,
    *,
    step_duration: float = 1.0,
) -> Iterator[BmFrame]:
    """Genera los frames de la simulación paso a paso, sin bloquear al inicio.

    El frame del paso 0 (estado inicial) se entrega sin consumir RNG ni
    ejecutar paso alguno. Cada `next()` posterior avanza exactamente un
    paso (vía `run_step` si el motor lo expone, vía el driver multinomial
    si es el stub, o vía el resultado en bloque si es otro `BmEngine`).
    Consumir o no consumir frames no altera la trayectoria.
    """
    duration = _validate_step_duration(step_duration)  # validación ansiosa, antes del primer `yield`
    return _iter_frames_impl(engine, entrada, duration)


def _iter_frames_impl(engine: BmEngine, entrada: BmInput, step_duration: float) -> Iterator[BmFrame]:
    n_states = entrada.n_states
    yield BmFrame(
        step=0,
        simulated_time=0.0,
        state=entrada.initial_state.copy(),
        transition=np.zeros((n_states, n_states), dtype=np.int64),
    )
    if entrada.n_steps == 0:
        return

    if isinstance(engine, StepBmEngine) or isinstance(engine, StubBmEngine):
        rng = np.random.default_rng(entrada.seed)
        state = entrada.initial_state.copy()
        for step in range(1, entrada.n_steps + 1):
            if isinstance(engine, StepBmEngine):
                nxt_raw, transition_raw = engine.run_step(entrada, state.copy(), rng)
                nxt = np.array(nxt_raw, dtype=np.int64, copy=True)
                transition = np.array(transition_raw, dtype=np.int64, copy=True)
            else:
                nxt, transition = _multinomial_step(rng, state, entrada.transition_matrix)
            if nxt.shape != entrada.initial_state.shape:
                raise ValueError(f"run_step devolvió un estado con forma {nxt.shape}; se esperaba {entrada.initial_state.shape}")
            yield BmFrame(step=step, simulated_time=step * step_duration, state=nxt, transition=transition)
            state = nxt
        return

    # Fallback para un BmEngine sin run_step: el cálculo en bloque ocurre
    # recién al pedir el primer frame avanzado, no al crear el generador;
    # a partir de ahí los frames se entregan uno a uno.
    salida = run_bm(engine, entrada)
    salida_frames = salida.frames
    for step in range(1, entrada.n_steps + 1):
        transition_bulk: NDArray[np.int64] | None = np.array(salida_frames[step], dtype=np.int64, copy=True) if salida_frames is not None else None
        yield BmFrame(
            step=step,
            simulated_time=step * step_duration,
            state=np.array(salida.trajectories[step], dtype=np.int64, copy=True),
            transition=transition_bulk,
        )


def persist_frame(frame: BmFrame, output_dir: str | Path) -> Path:
    """Persiste un frame como `<output_dir>/frame_{step:06d}.npz` (headless).

    Claves del `.npz`: `state`, `step`, `simulated_time` y `transition`
    (solo si el frame la trae). Devuelve la ruta escrita.
    """
    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"frame_{frame.step:06d}.npz"
    step_arr = np.array(frame.step, dtype=np.int64)
    simulated_time_arr = np.array(frame.simulated_time, dtype=np.float64)
    if frame.transition is None:
        np.savez(path, state=frame.state, step=step_arr, simulated_time=simulated_time_arr)
    else:
        np.savez(path, state=frame.state, step=step_arr, simulated_time=simulated_time_arr, transition=frame.transition)
    return path


def persist_frames(frames: Sequence[BmFrame], output_dir: str | Path) -> tuple[Path, ...]:
    """Persiste una secuencia de frames en `output_dir`; devuelve las rutas."""
    return tuple(persist_frame(frame, output_dir) for frame in frames)


def build_streaming_manifest(
    entrada: BmInput,
    engine_name: str,
    engine_version: str,
    frames: Sequence[BmFrame],
    frame_paths: Sequence[str | Path] | None = None,
    *,
    binary_path: str | None = None,
) -> dict[str, object]:
    """Manifest serializable (JSON) de una ejecución incremental.

    Parte del manifest de BM-001 (`build_manifest`: contrato, motor e
    inputs con su hash) y añade `streaming.frames`: una entrada por
    frame con `step`, `simulated_time`, `state_hash`, `total` y `path`
    (la ruta del `.npz` si el frame se persiste; `None` si no). Las rutas
    se guardan tal cual se construyeron (`output_dir / nombre`).
    """
    if frame_paths is not None and len(frame_paths) != len(frames):
        raise ValueError(f"frame_paths tiene {len(frame_paths)} rutas para {len(frames)} frames")
    manifest = build_manifest(entrada, engine_name, engine_version, binary_path)
    entries: list[dict[str, object]] = []
    for index, frame in enumerate(frames):
        path: str | None = None
        if frame_paths is not None:
            path = str(frame_paths[index])
        entries.append(
            {
                "step": frame.step,
                "simulated_time": frame.simulated_time,
                "state_hash": frame.state_hash,
                "total": frame.total,
                "path": path,
            }
        )
    manifest["streaming"] = {"n_frames": len(frames), "frames": entries}
    return manifest


@dataclass(frozen=True, eq=False)
class StreamingRun:
    """Resultado de una ejecución incremental completa.

    frames: todos los frames emitidos, en orden (paso 0 primero).
    manifest: el dict de `build_streaming_manifest` (ya escrito a
        `manifest.json` en `output_dir` si se persistió).
    frame_paths: rutas de los `.npz` persistidos; vacío si no hubo disco.
    """

    frames: tuple[BmFrame, ...]
    manifest: dict[str, object]
    frame_paths: tuple[Path, ...] = ()

    @property
    def final_state(self) -> NDArray[np.int64]:
        """Estado del último frame (copia)."""
        if not self.frames:
            raise ValueError("StreamingRun sin frames")
        return np.array(self.frames[-1].state, dtype=np.int64, copy=True)

    @property
    def trajectories(self) -> NDArray[np.int64]:
        """(n_steps+1, n_states) con el estado de cada frame, en orden."""
        if not self.frames:
            return np.zeros((0, 0), dtype=np.int64)
        return np.array([frame.state for frame in self.frames], dtype=np.int64)

    @property
    def output_dir(self) -> Path | None:
        """Directorio de persistencia inferido de `frame_paths`, si hay."""
        return self.frame_paths[0].parent if self.frame_paths else None


def run_incremental(
    engine: BmEngine,
    entrada: BmInput,
    *,
    step_duration: float = 1.0,
    on_frame: FrameCallback | None = None,
    on_progress: ProgressCallback | None = None,
    output_dir: str | Path | None = None,
) -> StreamingRun:
    """Ejecuta la simulación consumiendo `iter_frames` hasta el final.

    Por cada frame, en este orden: se acumula, se persiste si hay
    `output_dir` (`.npz` por frame + `manifest.json` al cerrar), se pasa
    a `on_frame` (consumo estilo visualización) y se reporta progreso a
    `on_progress(step, n_steps, simulated_time)` —empezando en el paso 0.

    Ningún callback participa en el cálculo: el resultado es idéntico con
    y sin callbacks, y es el del stub si `engine` es `StubBmEngine`.
    """
    destination = Path(output_dir) if output_dir is not None else None
    frames: list[BmFrame] = []
    paths: list[Path] = []
    for frame in iter_frames(engine, entrada, step_duration=step_duration):
        frames.append(frame)
        if destination is not None:
            paths.append(persist_frame(frame, destination))
        if on_frame is not None:
            on_frame(frame)
        if on_progress is not None:
            on_progress(frame.step, entrada.n_steps, frame.simulated_time)

    frame_tuple = tuple(frames)
    path_tuple = tuple(paths)
    manifest = build_streaming_manifest(
        entrada,
        engine.name,
        engine.version,
        frame_tuple,
        frame_paths=path_tuple if destination is not None else None,
    )
    if destination is not None:
        destination.mkdir(parents=True, exist_ok=True)
        (destination / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return StreamingRun(frames=frame_tuple, manifest=manifest, frame_paths=path_tuple)


def run_headless(
    engine: BmEngine,
    entrada: BmInput,
    output_dir: str | Path,
    *,
    step_duration: float = 1.0,
    on_frame: FrameCallback | None = None,
    on_progress: ProgressCallback | None = None,
) -> StreamingRun:
    """Modo headless: simula y persiste frames + manifest, sin ventana.

    Es `run_incremental` con `output_dir` obligatorio. No importa ninguna
    librería gráfica: la «visualización» queda del lado del consumidor
    (generador/callbacks), que puede pintar cada frame si quiere.
    """
    return run_incremental(
        engine,
        entrada,
        step_duration=step_duration,
        on_frame=on_frame,
        on_progress=on_progress,
        output_dir=output_dir,
    )
