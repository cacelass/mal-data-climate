# BM-001 — Frontera Python ↔ BM

Contrato entre Python (prepara la entrada, analiza la salida) y el BM (simulador/visualizador). Código: `mal_data_climate/bm/` (`contract.py`, `stub.py`, `runner.py`). Tests: `tests/test_bm_contract.py`.

## Ownership

| Quién | Responsabilidad |
|---|---|
| Python | Construir la entrada, fijar la semilla, analizar la salida. |
| BM | Simular/visualizar. No decide parámetros ni interpreta resultados. |

Todo el repo habla con el BM por **una única frontera**: `run_bm(engine, entrada)` en `runner.py`. Nadie más construye argv ni conoce la CLI del binario.

## Versión del contrato

`SCHEMA_VERSION = "1.0.0"` (`contract.py`). Entrada y salida la llevan explícita; un motor que reciba otra versión la rechaza con `ValueError`. Todo cambio incompatible de campos o validaciones sube la versión mayor.

## Entrada — `BmInput`

| Campo | Forma / rango | Significado |
|---|---|---|
| `transition_matrix` | `(n, n)`, finita, `>= 0`, filas suman 1 | P(siguiente=j \| actual=i) |
| `initial_state` | `(n,)`, enteros `>= 0` | Conteos iniciales |
| `parameters` | `dict[str, float]` finitos | Parámetros libres del experimento |
| `seed` | `int >= 0` | Misma semilla + misma entrada ⇒ misma salida |
| `n_steps` | `int >= 0` | Pasos a simular |
| `schema_version` | `"1.0.0"` | Versión del contrato |

Cualquier violación (matriz no estocástica, negativos, no enteros, forma incorrecta, semilla negativa, versión distinta) se rechaza en construcción con `ValueError`.

## Salida — `BmOutput`

| Campo | Forma / rango | Significado |
|---|---|---|
| `trajectories` | `(n_steps+1, n)`, enteros `>= 0` | Conteos por paso; fila 0 = inicial, última = `final_state`. El total se conserva en cada paso |
| `frames` | Opcional: `(n_steps+1, n, n)`, `>= 0`, paso 0 a ceros | Conteos de transición i→j por paso (para visualización); `None` si el motor no lo produce |
| `schema_version` | `"1.0.0"` | Versión del contrato |

## Motores (`BmEngine`)

`runner.BmEngine` es un `Protocol` con `name`, `version` y `run(entrada) -> BmOutput`. `run_bm` es el único camino: ejecuta el motor y valida que la trayectoria tenga exactamente `n_steps+1` filas y arranque del estado inicial.

- **Stub** (`stub.py`, `StubBmEngine`, versión `stub-1.0.0`): determinista por semilla, sin binario. Cada paso reparte los individuos de cada estado con una multinomial según la fila de la matriz, usando `numpy.random.default_rng(seed)`. Sustituye al binario en tests/desarrollo; no es el modelo científico.
- **Real**: pendiente de que exista el binario C++. Cuando exista, un motor que lo invoque debe cumplir el mismo `Protocol` (y el mismo determinismo por semilla).

## Build reproducible

Un único comando: `make bm-build`.

- Con fuente real en `external/bm/CMakeLists.txt` compilaría: `cmake -S external/bm -B build/bm && cmake --build build/bm`.
- **Hoy no hay fuente C++ en el repo** (verificado: sin `external/bm/`, sin CMakeLists, sin `*.cpp`), así que el target imprime ese diagnóstico y termina sin romper nada.

## Manifest de ejecución

`build_manifest(entrada, engine_name, engine_version, binary_path=None)` devuelve un dict JSON-serializable y reproducible con: versión del contrato, motor (nombre, versión, ruta del binario si la hay) y los inputs (hash sha256 de la entrada canónica — matriz, estado inicial, semilla, pasos y parámetros ordenados —, semilla, pasos, estados, total inicial y parámetros). Sirve para registrar qué versión de contrato/motor produjo una salida dada.

## Búsqueda del binario y test de humo

`find_bm_binary()` busca, en orden: `$BM_BINARY`, `./bm`, `./build/bm`. El test de humo `test_humo_stub_vs_real` lleva `skipif` sobre esa búsqueda: **sin binario se salta (honestidad: nunca finge éxito)**; con binario verifica que existe/es ejecutable y que el stub cumple el contrato de referencia. La comparación numérica completa stub-vs-real requiere el motor real (feature posterior).
