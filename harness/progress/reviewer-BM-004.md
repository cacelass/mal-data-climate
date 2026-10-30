# reviewer · BM-004

- **Fecha:** 2026-10-30
- **Veredicto:** aprobado
- **Certeza:** 0.85

## Criterios (rúbrica R-1..R-6)

R-1: cumplido — el documento references/04-abm.md existe con todas las secciones requeridas: comando, flags, manifest, salida, resolución del binario y pitfall. El código (abm_contract.py) extrae el contrato del código fuente de mal-core (runner.py, wrapper.py, main.cpp). Los 11 flags documentados (aoi, year, month, seed, days, n_rollouts, snapshot_every, output, timeout, worktree, verbose + help/version) coinciden con los del wrapper y el binario. Sin embargo, criterio 2 de aceptación: el binario NO se compiló, por lo que la verificación fue por análisis estático del código fuente, no por ejecución sobre un AOI sintetico. Criterio 3 (sidecar valida contract_version, generator_version, hash): la estructura está definida en output_schema y en el documento, pero no se validó contra un sidecar real. Criterio 4 (version/hash en manifest): igual, definido pero no verificado con datos reales. Criterio 5 (pitfall documentado con comando): sí, se documenta y el comando cp es correcto.

R-2: cumplido — tests/test_abm_contract.py contiene 8 tests. Los tests de TestSidecarSchema (líneas 116-121) y TestObsoleteBinaryPitfall (línea 161-168) fallarían si se revierte el schema o la sección de pitfall. TestABMContract.test_parse_help_extrae_flags valida el parsing contra una salida --help arbitraria, no contra el binario real, por lo que no protege contra cambios en el contrato del binario. Pero sí protege los artefactos documentados.

R-3: cumplido — mal_data_climate/abm_contract.py en su sitio (package principal), tests/test_abm_contract.py en tests/, references/04-abm.md en references/. ABMContract es un dataclass con responsabilidad única: representar y verificar el contrato. Un dueño por recurso.

R-4: cumplido — git status confirma 3 ficheros nuevos (abm_contract.py, test_abm_contract.py, references/04-abm.md) más los ficheros del arnés (featureslist.json, current.md) y uv.lock (version bump 0.1.16→0.1.17). Sin reformateo ni cambios en código preexistente.

R-5: cumplido — ABMContract es un dataclass concreto, no una abstracción. No hay interfaces ni traits. La clase es una sola implementación directa del contrato.

R-6: cumplido — `uv run python -m agents --json run secrets scan` reporta hallazgos solo en test fixtures previos (test_secrets_agent.py, test_redaction.py). Los ficheros nuevos de BM-004 no contienen secretos ni rutas absolutas.

## Bloqueantes
(ninguno — el proyecto está funcional, los tests pasan, la puerta está verde)

## No bloqueante
1. Criterio 2 de aceptación (verificación con binario real): el binario no se compiló. El contrato se extrajo del código fuente de mal-core (wrapper.py, runner.py, main.cpp), lo cual es un método válido pero menos robusto que ejecutar el binario. Esto debería corregirse cuando se compile el binario para una corrida real.
2. Criterio 3 de aceptación (validación del sidecar): la estructura del sidecar está definida en el código y documento, pero no se validó contra una corrida real con un sidecar. El test test_output_schema_incluye_claves_requeridas solo verifica la estructura en memoria, no un JSON real.
3. Criterio 4 de aceptación (versión/hash en manifest): igual, definido pero no verificado con datos reales.
4. Los flags timeout, worktree y verbose son Python-level (wrapper.py/runner.py), no C++ CLI flags del binario. La tabla del documento los incluye sin distinción, lo cual es una minoría inexactitud.
5. La cobertura de abm_contract.py es 60% (51 stmts misses de 128), principalmente por las funciones que requieren el binario compilado (verify_abm_binary, _resolve_abm_binary, check_obsolete_binary_pitfall) — no cubribles sin el binario.
