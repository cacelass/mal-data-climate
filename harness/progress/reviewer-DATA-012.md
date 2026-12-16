# reviewer · DATA-012

- **Fecha:** 2026-12-16
- **Veredicto:** aprobado
- **Certeza:** 0.85

## Criterios (rúbrica R-1..R-7)
R-1: cumplido — 4/4 criterios de aceptación con evidencia reproducida (loader por ventana + manifiesto sha256 516/516 verificado; comparación v2-v3 reproducida fila a fila; incumbente v3 reproducido en la ventana declarada 2000-01..2018-03: coastal -0.0461, forest +0.3112, savanna -0.0103; hindcast -0.0452).
R-2: cumplido — tests/test_chirps_v3.py (15 passed, OMP=1): ventana, nodata, reintentos, manifiesto sha256, huecos, reanudación, comparación (sesgo/std/terciles), hindcast, demo offline, incumbente. Borrar el módulo rompe la colección.
R-3: cumplido — módulo nuevo en mal_data_climate/data/download/chirps_v3.py; chirps.py (v2) y evaluation/ intactos; datos v3 en data/raw/chirps_v3 separados de la caché v2; reutiliza evaluation.real_data/hindcast y ml.eani_cani sin reimplementar.
R-4: cumplido — el diff de la feature son 3 ficheros nuevos + datos fuera de git (gitignore data/**); uv.lock/exploration_state/cost-ghana son ruido previo del árbol de trabajo, no del diff.
R-5: cumplido — sin interfaces/abstracciones de una sola implementación; dos productos (COG y tif África) ambos implementados y probados.
R-6: cumplido para la feature — grep de secretos/rutas absolutas en los ficheros nuevos: limpio. secrets scan del repo devuelve 13 hallazgos solo en fixtures preexistentes de agents/tests (test_redaction, test_secrets_agent), ninguno en ficheros DATA-012.
R-7: cumplido en tablas (36 filas de comparación, JJAS y CRPSS reproducidos exactos) con una imprecisión no bloqueante en prosa: 'ratio std ene/dic: 1,7–3,9' cuando el rango real de la tabla es 1,3–3,9.

## Verificado en esta sesión (acotado, sin gate)
- OMP_NUM_THREADS=1 uv run pytest tests/test_chirps_v3.py -q → 15 passed in 4.16s
- ruff check (módulo+tests) → All checks passed; mypy --strict chirps_v3.py → Success
- 516 .npy, 516/516 sha256 y bytes del manifiesto verificados; gaps: []; 1982-01..2024-12 completo; 28 962 048 B ≪ 10 GB de presupuesto (budget.replace_file lo aplica)
- --compare reproducido: sesgo global +8,93% (doc +8,9%), 34/36 celdas positivas, JJAS corr 0.9571/0.9506/0.9731, terciles 0.8430/0.8256/0.8430
- --incumbent en la ventana del doc (2000-01..2018-03, 219 meses) reproducido exacto v2 y v3 (test 2008-2017, 10 años)
- --demo offline ejecutado (fixture sintética etiquetada)
- Sin mezcla de versiones: v2 y v3 se cargan de directorios distintos; comparación y cada corrida de incumbente/hindcast usan una sola versión por series.

## Bloqueantes
(vacío)

## No bloqueante
- Doc 26, párrafo tras la tabla: el rango 'ratio std ene/dic: 1,7–3,9' no cuadra con la tabla (mínimo real 1,303, coastal dic). Corregir a 1,3–3,9 o acotar la afirmación.
- El CLI --incumbent usa el rango start/end pasado (por defecto 1982-2024), que no reproduce la tabla del doc (ventana 2000-01..2018-03); la tabla sí se reproduce llamando a las funciones con esa ventana. Vale la pena documentar el comando exacto.
- No se ejecutó harness gate/suite completa: revisión acotada por indicación del líder; queda para el cierre.
