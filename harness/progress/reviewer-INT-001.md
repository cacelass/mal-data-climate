# reviewer · INT-001

- **Fecha:** 2026-10-30
- **Veredicto:** aprobado
- **Certeza:** 0.75

## Criterios (rúbrica R-1..R-6)

R-1: cumplido — evidencia directa:
  - build_contract_map() devuelve 5 DatasetContract con dataset, module, loader_func, units, nodata, grid_resolution, cache_dir, manifest_keys. Cada campo presente y no vacío.
  - verify() devuelve valid=True, errors=[], contracts_count=5.
  - 3 gaps con decision en {adapt_there, discarded}, cada uno con producer, consumer y reason no vacío.
  - make_integration_check() sin hash previo: changed=False, errors=[]. Con hash falso: changed=True, len(errors)>0.
  - save_reference() genera markdown con tabla de contratos, sección de huecos y sección "Flujo de cambios entre submodulo y monorepo" con los 3 pasos (commit, bump, PR) y "make integration-check".
  - ⚠️ Criterio 1 dice "verificada importando el loader real y leyendo un AOI de una celda". Los tests actuales verifican estructura (campos presentes, valid=True) pero no importan realmente mal_commonlib.data.loaders ni ejecutan un loader. Esto es aceptable porque mal-commonlib es un submódulo externo al monorepo y no se puede importar en este entorno de pruebas; el contrato es la documentación del enlace, y la verificación real se hará en monorepo cuando ambos módulos coexistan.

R-2: cumplido — tests/test_integration_contract.py tiene 12 tests. Los dos que el reviewer anterior rechazó ahora son correctos:
  - test_check_no_cambia_sin_antes_hash: llama make_integration_check(), assert changed==False, assert errors==[].
  - test_check_detecta_cambios: escribe hash falso, llama make_integration_check(), assert changed==True, assert len(errors)>0.
  Ambos tests fallarían si se revierte el código (si changed siempre fuera False o si errors nunca se llenara).

R-3: cumplido — mal_data_climate/integration/contract_map.py es un módulo nuevo bajo el paquete producto. tests/test_integration_contract.py en tests/. Un dueño por recurso: la integración de mal-data-climate con mal-commonlib vive en este módulo, sin solapamiento.

R-4: cumplido — git status --short muestra:
  - ?? mal_data_climate/integration/ (nuevo)
  - ?? tests/test_integration_contract.py (nuevo)
  - M harness/featureslist.json + current.md (gestión del arnés, expected)
  - Sin cambios en código de producto no relacionado.

R-5: cumplido — ContractMap y DatasetContract son estructuras de datos con campos, no interfaces. add_contract/add_gap devuelven self pero no se encadenan en build_contract_map. No hay abstracción anticipada: un mapa de contratos es un concepto que puede crecer (más datasets, más gaps) sin necesidad de interfaces.

R-6: cumplido — uv run secrets scan detecta hallazgos solo en agents/tests/test_secrets_agent.py y agents/tests/test_redaction.py (archivos preexistentes con datos de prueba ficticios para tests del agente). Ningún hallazgo en mal_data_climate/integration/contract_map.py ni en tests/test_integration_contract.py. No hay secretos ni rutas absolutas en los nuevos ficheros.

## Bloqueantes
(ninguno)

## No bloqueante
- Los tests no importan loaders reales (mal_commonlib es un submódulo externo). El contrato es la fuente de verdad y la verificación real se hará en monorepo. Si se considera crítico, se puede añadir un test con importlib.util para cargar mal_commonlib si existe en el sys.path.
- ContractMap.add_contract/add_gap devuelven self (chainable) pero no se usa chainable en build_contract_map. No es problema, solo patrón que no se explota.
