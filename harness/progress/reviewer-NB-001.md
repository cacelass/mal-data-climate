# reviewer · NB-001

- **Fecha:** 2026-12-05
- **Veredicto:** rechazado
- **Certeza:** 0.95

## Criterios (rúbrica R-1..R-6)

R-1: no cumplido — Criterio de aceptación 3 requiere "sin rutas absolutas". Los ficheros notebooks/01_charcos.py (línea 25: `data_dir = Path("/tmp/nb01_test")`) y notebooks/02_abm_loop.py (línea 54: `data_dir = Path("/tmp/nb02_test")`) contienen rutas absolutas. Criterios 1, 2, 4, 5 sí se cumplen: las 5 dependencias (GLOBAL-008, GLOBAL-013, INT-001, BM-004, HAB-001) están done; hay un notebook por pregunta con conclusión escrita; los 3 ficheros de referencia existen en docs/references/; el test suite pasa (5 passed). Criterio 3 (sin superar 10 GB) pasa por vía indirecta (simulaciones ligeras).

R-2: cumplido — tests/test_notebooks.py contiene test_notebook_01_puddle_monotonic y test_notebook_02_abm_loop que dependen de las funciones implementadas; si se revierte el diff los tests fallan.

R-3: cumplido — Los notebooks viven en notebooks/ y los tests en tests/, las referencias en docs/references/. Un dueño por recurso.

R-4: cumplido — El diff solo toca los 6 ficheros nuevos declarados: 3 notebooks, 3 referencias, 1 test. Sin reformateos ni cambios extra.

R-5: cumplido — No hay abstracción anticipada. Las funciones son concretas y directamente ejecutables.

R-6: no cumplido — Rutas absolutas en notebooks/01_charcos.py (línea 25, `/tmp/nb01_test`) y notebooks/02_abm_loop.py (línea 54, `/tmp/nb02_test`). El `secrets scan` devuelve success=false (hallazgos preexistentes en agents/tests/ no relacionados con este diff), pero las rutas absolutas en los notebooks son nuevas y bloqueantes.

## Bloqueantes
- Rutas absolutas en notebooks/01_charcos.py y notebooks/02_abm_loop.py: ambas usan `Path("/tmp/...")` como data_dir en las funciones `simulate_puddle_query` y `simulate_abm_loop`. Deben usarse rutas relativas o resolver desde el directorio del módulo (`Path(__file__).parent`).
- Criterio de aceptación 3 ("sin rutas absolutas") queda incumplido por lo anterior.

## No bloqueante
- El `secrets scan` devuelve success=false pero todos los hallazgos son en `agents/tests/test_secrets_agent.py` y `agents/tests/test_redaction.py` — fixtures de test preexistentes, no parte del diff NB-001.
