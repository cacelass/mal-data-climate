# BM-002 — Streaming incremental de frames del BM

Referencia del contrato de frontera en [`10-bm-frontera.md`](10-bm-frontera.md) (BM-001). Código nuevo: `mal_data_climate/bm/streaming.py`. Tests: `tests/test_bm_streaming.py`. Este módulo se construyó en paralelo a BM-001 usando su contrato tal cual (`contract.py`, `stub.py`, `runner.py` intactos).

## Problema

`StubBmEngine.run(entrada)` devuelve la trayectoria completa de una vez. Para visualizar/progresar sin esperar al final, el consumidor Python necesita recibir frames paso a paso: el primero debe llegar antes de que la simulación haya terminado, y recorrer el generador no debe adelantar el cálculo.

## Driver incremental sobre el stub

El stub de BM-001 no expone paso a paso, así que `streaming.py` incluye un driver propio que replica su lógica exactamente:

- mismo generador: `numpy.random.default_rng(entrada.seed)`;
- mismos pasos de `rng.multinomial(count, transition_matrix[origin])`, en el mismo orden de orígenes (`0..n-1`) y omitiendo en ambos los conteos cero;
- mismo resultado por frame: `state` (conteos del paso) y `transition` (conteos i→j; fila 0 = ceros en el paso 0).

Consecuencia verificable en tests: la trayectoria y los frames de `iter_frames` son **idénticos** a `run_bm(StubBmEngine(), entrada)` de BM-001, paso a paso.

### Para el binario real: basta `run_step`

El driver detecta motores con un método `run_step` y los usa directamente, sin pasar por la lógica multinomial:

```python
class StepBmEngine(BmEngine, Protocol):  # propuesta de extensión del Protocol de BM-001
    def run_step(self, entrada, state, rng) -> tuple[next_state, transition]: ...
```

Es decir: cuando exista el motor real, añadir `run_step` (con esa firma: estado actual → siguiente estado + conteos de transición, usando el RNG recibido) basta para disponer del modo incremental; el resto de la API de este módulo no cambia. `StepBmEngine` vive hoy en `streaming.py` y no en `runner.py` porque BM-001 estaba en curso en paralelo y su Protocol no se tocó.

Con un `BmEngine` sin `run_step` y distinto del stub, el fallback es honesto: el cálculo en bloque ocurre al pedir el primer frame avanzado (no al crear el generador ni al pedir el paso 0) y a partir de ahí los frames se entregan uno a uno. Es incremental en la entrega, no en el cómputo.

## API

| Función / tipo | Qué hace |
|---|---|
| `iter_frames(engine, entrada, *, step_duration=1.0) -> Iterator[BmFrame]` | Generador perezoso: el frame del paso 0 sale sin consumir RNG; cada `next()` posterior avanza exactamente un paso. Valida `step_duration` al momento (no al iterar). |
| `run_incremental(engine, entrada, *, step_duration=1.0, on_frame=None, on_progress=None, output_dir=None) -> StreamingRun` | Consume `iter_frames` hasta el final: acumula frames, persiste si hay `output_dir`, llama a `on_frame(frame)` (consumo estilo visualización) y a `on_progress(step, n_steps, simulated_time)` tras cada frame, empezando en el paso 0. |
| `run_headless(engine, entrada, output_dir, ...)` | Envoltorio de `run_incremental` con `output_dir` obligatorio: modo headless sin ventana. |
| `BmFrame` | `step`, `simulated_time`, `state`, `transition` (+ `total`, `n_states`, `state_hash`). |
| `build_streaming_manifest(...)` | Manifest JSON-serializable (ver abajo). |
| `persist_frame` / `persist_frames` | Escriben `.npz` por frame en un directorio. |
| `hash_state(state)` | sha256 de los bytes int64 contiguos del estado. |
| `StreamingRun` | `frames`, `manifest`, `frame_paths`, con `final_state`, `trajectories` y `output_dir`. |

### Frames y tiempo simulado

Cada `BmFrame` lleva su paso temporal: `step` es el índice (0 = estado inicial) y `simulated_time = step * step_duration` (por defecto `1.0` por paso). No hay calendario: si una entrada define su propio paso temporal, quien llama pasa el `step_duration` correspondiente.

## Manifest serializable

`build_streaming_manifest` parte del manifest de BM-001 (`build_manifest`: `schema_version`, `engine` y `inputs` con el hash de la entrada) y añade una sección `streaming`:

```json
{
  "schema_version": "1.0.0",
  "engine": {"name": "stub", "version": "stub-1.0.0", "binary": null},
  "inputs": {"hash": "…", "seed": 42, "n_steps": 5, "n_states": 2, "initial_total": 1000, "parameters": {"alpha": 0.5}},
  "streaming": {
    "n_frames": 6,
    "frames": [
      {"step": 0, "simulated_time": 0.0, "state_hash": "…", "total": 1000, "path": null},
      {"step": 1, "simulated_time": 1.0, "state_hash": "…", "total": 1000, "path": "/ruta/frame_000001.npz"}
    ]
  }
}
```

- `state_hash`: sha256 de los bytes int64 contiguos del estado del frame.
- `path`: la ruta del `.npz` si el frame se persiste (`output_dir/frame_{step:06d}.npz` tal cual se construyó); `None` si no hubo persistencia.
- `total`: individuos del frame (se conserva entre pasos).

El dict es JSON-serializable (`json.dumps` en los tests). Si `run_incremental` recibió `output_dir`, también escribe ese mismo dict como `manifest.json` dentro del directorio al cerrar la ejecución.

## Persistencia headless

```python
from mal_data_climate.bm import StubBmEngine
from mal_data_climate.bm.streaming import run_headless

resultado = run_headless(motor, entrada, "salida/frames")          # disco, sin GUI
resultado = run_incremental(motor, entrada, output_dir="salida/frames")
```

Cada frame se guarda como `frame_{step:06d}.npz` con las claves `state`, `step`, `simulated_time` y `transition` (si el motor la reporta). `streaming.py` importa solo stdlib + numpy + el contrato BM-001: **ninguna dependencia gráfica**. La «visualización» queda como consumo del lado del llamador —un generador o los callbacks `on_frame`/`on_progress`—, que puede pintar cada frame con la librería que elija sin que este módulo lo sepa.

## La visualización no altera el resultado

Los callbacks son observadores puros: no alimentan la simulación. Los tests demuestran que el estado final (y la trayectoria completa) es el mismo en tres caminos: `run_bm` en bloque (BM-001), `run_incremental` sin consumir nada y `run_incremental`/`iter_frames` consumiendo todos los frames —incluso abandonando un generador a mitad, que no contamina la ejecución siguiente, gracias al determinismo por semilla.

## Incrementalidad, verificada no afirmada

No basta con que un generador «vaya cediendo» filas de un resultado ya calculado. Los tests lo separan:

- Con un motor de prueba `run_step` que cuenta llamadas y prohíbe `run()`: tras crear el generador y tras el primer `next()` (paso 0) el contador sigue en 0; cada `next()` posterior suma exactamente 1 — el cálculo se adelanta solo lo que el consumidor pide.
- Con el stub: tras un único `next()` el generador no está agotado (quedan `n_steps` frames).
- `on_progress`/`on_frame` reciben el frame del paso 0 antes de que exista ningún otro, con `(step, n_steps, simulated_time)` monótono.

## Limitaciones conocidas

- **Memoria**: `run_incremental` acumula todos los frames en `StreamingRun.frames`. Para trayectorias muy largas, consumir `iter_frames` directamente (sin acumular) o persistir por frame evita retener todo en RAM; la persistencia ocurre frame a frame de todos modos.
- **`run_step` es propuesta**: la firma vive en `streaming.py`; moverla al `Protocol` de `runner.py` es trabajo del líder tras cerrar BM-001, no de esta feature (que no toca ficheros de BM-001).
- **Fallback en bloque**: un `BmEngine` sin `run_step` ni stub computa todo al pedir el primer frame avanzado (documentado arriba); la entrega sigue siendo incremental.
- **Tiempo simulado simple**: `step * step_duration`, sin fechas ni husos; el paso temporal lo define quien llama.
- **Sin binario real**: como en BM-001, no hay binario C++ en este entorno; la equivalencia stub↔incremental se verifica contra el stub determinista.
