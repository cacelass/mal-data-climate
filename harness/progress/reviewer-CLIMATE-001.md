# reviewer · CLIMATE-001

- **Fecha:** 2026-10-25
- **Veredicto:** aprobado
- **Certeza:** 0.90

## Veredicto: APROBADO

Revisión ejecutada en esta sesión. No acepté las cifras del informe: las reproduje contra los datos reales.

## Criterios (rúbrica R-1..R-7)

R-1: cumplido — los 4 criterios de aceptación se comprueban ejecutando, no leyendo.
- Criterio 1 (años completos, no celdas): `uv run pytest tests/test_analog.py -q` -> 6 passed in 3.90s. Inspección de `mal_data_climate/data/analog.py`: el único sorteo es `rng.choice(candidates, ...)` sobre índices de año y la salida es `fields[chosen].copy()`; no hay ningún índice de celda. Reproducción real con CHIRPS: de 1000 miembros, 1000/1000 coinciden exactamente con un año histórico y el conjunto es exactamente los 20 años-analog seleccionados para 2023.
- Criterio 2 (correlación espacial de ENSO): `test_las_trayectorias_preservan_la_correlacion_espacial` pasa y exige correlación media entre vecinos > 0.8. Con CHIRPS real (anual, celdas válidas) obtuve 0.9858459 con años-analog frente a -0.0001372 con muestreo celda a celda, consistente con la doc (0,986 / -0,000).
- Criterio 3 (P10-P90 regional no subestimado): `test_el_p10_p90_regional_no_es_menor_que_el_individual` no compara dos números arbitrarios: construye un campo con `Y_t(s) = mu(s) + e_t + eps_t(s)`, donde `e_t` es una anomalía común por año y `eps_t(s)` ruido iid por celda; genera el ensemble por años y otro muestreando un año por celda, agrega la región y compara los anchos. Es exactamente la demostración de que `Var(e_t)` sobrevive con años completos y se cancela con celdas independientes. Reproducción real (CHIRPS 1981-2024, objetivo 2023, ONI 0.814, 20 años-analog, 1000 miembros, 12.491 celdas, seed=0): años-analog P10/P50/P90 = 1020.92/1148.61/1295.06 (ancho 274.14 mm/año); independiente = 1176.41/1178.28/1180.13 (ancho 3.72); ratio 73.69. Coincide con la doc.
- Criterio 4 (documentación): `docs/knowledge/01-coherencia-espacial.md` (195 líneas) explica el problema, la fórmula `Var(e_t)+Var(eps)/n` frente a `Var(eps)/n`, la selección por fase ENSO/ONI, el uso de la API, la evidencia real, los trade-offs y los modos de fallo.

R-2: cumplido — si se revierte el comportamiento a muestreo por celda: el test 1 falla (ningún miembro coincidiría con un año real), el test 2 falla (la correlación de vecinos cae a ~0) y el test 3 falla (el ancho regional se hunde). Los tests son deterministas (seeds fijos) y no dependen de red: solo importan numpy/pytest y no leen `data/` ni hacen peticiones. `uv run pytest tests/test_analog.py -q` -> 6 passed.

R-3: cumplido — `analog.py` vive en `mal_data_climate/data/`, es numpy puro, no hace I/O ni escribe ficheros; no hay otro sampler Monte Carlo en el paquete que duplique el recurso. No toca `harness/` ni `docs/`; el documento es un fichero nuevo.

R-4: cumplido — `git diff --stat` solo muestra `harness/featureslist.json` (+10/-1) y `harness/progress/current.md` (metadatos del arnés). Los untracked son exactamente `mal_data_climate/data/analog.py`, `tests/test_analog.py`, `docs/knowledge/01-coherencia-espacial.md` y el informe del implementer. `git status`/`git diff` de `mal_data_climate/data/download/cli.py` están vacíos: NO se modificó. No hay reformateo masivo ni cambios en ficheros ajenos. `ruff check`, `ruff format --check` y `mypy --strict` pasan en los dos ficheros nuevos.

R-5: cumplido — no hay interfaces, clases ni jerarquías; son funciones planas. `get_ensemble_stats`/`compute_quantiles` son helpers pequeños usados por la doc y los tests, no una abstracción con una sola implementación. `review_file` marca P2 `sample_analog_ensemble` 7 argumentos y `select_analog_years` 11 ramas; son olores menores, no abstracción anticipada.

R-6: cumplido — no hay secretos ni rutas absolutas en los ficheros nuevos (`grep` de `/home/`, `/Users/`, `C:\` sin resultados). `secrets scan` devuelve 13 hallazgos, todos en `agents/tests/test_secrets_agent.py` y `agents/tests/test_redaction.py` (fixtures preexistentes, no tocados por la feature); ninguno en `analog.py`, `test_analog.py` ni la doc. El escáner usa el heurístico porque `detect-secrets` no está instalado.

R-7: cumplido — las cifras de la doc son reproducibles: con seed=0 obtuve exactamente 1020.92/1148.61/1295.06 y 1176.41/1178.28/1180.13, anchos 274.14/3.72 y ratio 274.14/3.72 = 73.69. La doc muestra 73,7; la relación se sostiene sobre los valores sin redondear (mostrar 274,1/3,7 da 74,1 solo por redondeo). ONI 2023 = 0.814167 y 12.491 celdas válidas también coinciden.

## Puerta

`uv run python -m agents --json run harness gate` -> `success=true`; pytest `211 passed, 1 skipped, 6 deselected, 13 warnings in 267.78s`; `rooms`/avisos solo el preexistente de python3 3.13 frente a 3.12.

## Bloqueantes

Ninguno.

## No bloqueante

1. `touched_files` de CLIMATE-001 incluye `mal_data_climate/data/download/cli.py`, pero git confirma que no se modificó. Es un overclaim de metadatos del claim; `harness finish` limpia `touched_files` al cerrar. No afecta al diff ni a los criterios.
2. Cobertura de `analog.py`: 81%. Quedan sin test las ramas de `_spread_years` (sin `target_year`/`ensos`), la conversión de ONI mensual y varias validaciones de error. Además, `test_cada_miembro_es_un_ano_completo_del_historico` usa `n_analog_years = n_years`, así que toma el early return y no ejerce la restricción por fase dentro del ensemble; la fase sí está cubierta por `test_select_analog_years_agrupa_por_fase_enso` y por la reproducción real. Añadir esos tests en una próxima pasada.
3. `review_file` reporta P2: 7 argumentos en `sample_analog_ensemble` y 11 ramas en `select_analog_years`. No justifica rechazo; no refactorizar ahora fuera del alcance.
4. `doctor checkup` falla por config/estructura preexistentes (`project_config` y `__init__.py` en la raíz), no por esta feature. La puerta real está verde.
5. La tabla de evidencia real no incluye el comando ni el seed; reproduje con seed=0 y coincide exactamente, pero dejarlo escrito mejora la auditabilidad.
6. El snippet de uso de la doc usa `mascara_ghana` sin definirla; es ilustrativo, no ejecutable tal cual.
7. La selección usa ONI anual; la descripción menciona estación/tendencia como similitud, pero ningún criterio de aceptación lo exige. Es una extensión futura, no un defecto de los 4 criterios.
8. La doc no está enlazada desde `docs/knowledge/index.md`; el RAG la indexa, pero un enlace mejora la descubribilidad.
