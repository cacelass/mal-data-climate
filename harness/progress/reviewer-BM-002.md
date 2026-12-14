# reviewer · BM-002

- **Fecha:** 2026-12-14
- **Veredicto:** aprobado
- **Certeza:** 0.90

## Criterios (rúbrica R-1..R-6)
R-1: cumplido — Verificación acotada ejecutada por el reviewer: `OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 uv run pytest tests/test_bm_streaming.py -q` = 16 passed. Criterio 1 (incremental): TestIncremental.test_el_calculo_avanza_solo_al_tirar_del_generador (contador 0 tras crear y tras paso 0, 1 tras un next() al paso 1, n_steps al final, run() en bloque nunca llamado) y test_motor_en_bloque_solo_calcula_al_pedir_el_paso_1. Criterio 2 (paso/manifest): frames con step/simulated_time/total; build_streaming_manifest con step, simulated_time, state_hash (sha256 bytes int64), total y path por frame, JSON-serializable y `manifest.json` en disco; test_rutas_desalineadas_rechazadas (ValueError si len(frame_paths)!=len(frames)). Criterio 3 (headless): run_headless/run_incremental(output_dir) escriben frame_{step:06d}.npz + manifest.json; streaming.py importa solo stdlib+numpy+contrato BM (sin matplotlib/tkinter/PySide/PyQt/plotly). Criterio 4 (no altera): equivalencia exacta de trayectorias y transitions contra run_bm(StubBmEngine()); mismo estado final con/sin callbacks/generador y tras abandonar un generador a mitad (tests pasados). Regresión BM-001: tests/test_bm_contract.py = 18 passed, 1 skipped.
R-2: cumplido — tests/test_bm_streaming.py (16 tests) falla si se revierte streaming.py (imports + API ausentes); el test por contador falla si el cómputo se adelanta (exige run_step_calls==0 en paso 0 y ==1 tras un next()) y el de equivalencia exacta falla si cambia el orden de consumo del RNG.
R-3: cumplido — El código vive en mal_data_climate/bm/streaming.py junto a la frontera BM, reutiliza contract.build_manifest y runner.run_bm/BmEngine, e importa StubBmEngine sin modificar las APIs de BM-001; la regresión de contrato pasa (18 passed, 1 skipped) y mypy --strict sobre streaming.py = Success, ruff = All checks passed.
R-4: cumplido — Alcance acotado a streaming.py + tests/test_bm_streaming.py + docs/references/13-bm-incremental.md. Por inspección, streaming.py solo importa contract.py/stub.py/runner.py de BM-001 (no los redefine ni cambia su contrato); en git esos ficheros de BM-001 figuran aún untracked en el árbol, por lo que la atribución es por contenido/imports y tests, no por diff histórico.
R-5: cumplido — Sin capas/interfaces especulativas de aplicación: BmFrame/StreamingRun son tipos concretos de la API. StepBmEngine es la extensión mínima y documentada necesaria para que el binario real exponga un paso (con fallback a BmEngine en bloque si no existe); queda registrado como propuesta a mover al Protocol de runner tras cerrar BM-001, no como framework anticipado.
R-6: cumplido — Grep acotado sobre los 3 ficheros: sin coincidencias de secretos ni rutas absolutas hardcodeadas (/home/, /Users/, password/secret/api-key/token/private-key). Las rutas se construyen desde el output_dir que pasa el llamador (frame_{step:06d}.npz); ninguna ruta absoluta está en el código.
Gate completo/init.sh: no ejecutado en esta revisión por instrucción expresa de verificación acotada (feature BM-002 aún pending con dep BM-001 sin cerrar en el arnés y agentes en paralelo en otros ficheros).

## Bloqueantes

## No bloqueante
- _multinomial_step replica el bucle del stub de BM-001 por diseño (BM-002 no debía tocar ficheros de BM-001 en paralelo); la equivalencia exacta está protegida por test. Al cerrar BM-001 convendría compartir un único paso multinomial para evitar deriva futura.
- StepBmEngine carece hoy de implementación de producción distinta del doble de test: moverla al Protocol de runner e implementarla en el motor real es trabajo posterior ya documentado en docs/references/13-bm-incremental.md.
- Un BmEngine sin run_step y distinto del stub usa fallback en bloque al pedir el primer frame avanzado (documentado); la entrega sigue siendo incremental.
