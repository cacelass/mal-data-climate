# reviewer · INT-005

- **Fecha:** 2026-12-15
- **Veredicto:** aprobado
- **Certeza:** 0.90

## Criterios de la enmienda (INT-005, cierre documental honesto)
1. Evidencia reproducible en mal-core: CUMPLIDO — docs/references/18-int004-alineacion.md:31-60 documenta comandos y 171 ficheros. Re-ejecutado por reviewer: files=171 (excl. .git/.pytest_cache/__pycache__), forcing_interannual=0 hits, parquet=0 hits, dirs *schema*=0; DailyForcing solo en pool_hydrology.py:53 y pool_hydrology.hpp:38.
2. Diff campo a campo vs DailyForcing: CUMPLIDO — 18:127-145: precip_mm mensual vs rain_mm diario (no intercambiables), soil_moisture vs water_frac (semánticas distintas), temperature_c ambiguo (aire vs water_temp_c), member_id/metadatos sin equivalente.
3. Propuesta adopción mal-core: CUMPLIDO — 18:175-206: schemas/forcing_interannual.py verbatim v1.0, dep pyarrow (hoy ausente, verificado 0 hits en pyproject/CMake), lector que rechaza schema_version!=1.0/duplicados/NaN-inf/fuera de rango, tests roundtrip+rechazos, capa de adaptación separada.
4. integration_contract.md actualizado: CUMPLIDO — diff acotado solo §Estado de alineación: re-verificado 2026-12-15, 0 hits, apunta a docs/references/18-int004-alineacion.md, sin cambio de contrato ni bump.
5. Roundtrip propio sin afirmar consumo en mal-core: CUMPLIDO — 18:147-173 e integration_contract:149-150 declaran que el lector de mal-core no existe/no aplicable; reviewer re-ejecutó OMP_NUM_THREADS=1 uv run pytest tests/test_forcing_export.py -q -> 35 passed.

## Criterios (rúbrica R-1..R-6)
R-1: cumplido — los 5 criterios de la enmienda verificados con greps re-ejecutados en mal-core, lectura de ambos docs y pytest propio (35 passed).
R-2: cumplido (exención de la enmienda para cierre documental) — git status acotado: solo M docs/integration_contract.md y ?? docs/references/18-int004-alineacion.md; forcing.py y su test intactos, tests del productor verdes (35 passed); revertir los docs no rompe el roundtrip.
R-3: cumplido — cambios solo en docs/ de este repo, mal-core solo leído; un dueño por recurso respetado, sin código nuevo.
R-4: cumplido — diff acotado a los 2 docs del alcance (integration +15/-5 en §Estado; 18 nuevo); working tree de agentes paralelos ignorado por instrucción expresa.
R-5: cumplido — sin abstracción anticipada: no se crea interfaz/schema en mal-core; la propuesta separa lector y adaptación futura explícita.
R-6: cumplido — grep de patrones de secreto en ambos docs = 0; único absoluto es el target MC=/home/.../mal-core del comando de evidencia reproducible (18:37), no dependencia de código ni secreto.

## Bloqueantes
(vacío)

## No bloqueante
- La ruta absoluta MC en 18:4,37 es específica de este workspace; cumple su función de reproducibilidad aquí, pero en otro clon habría que sustituirla por ../mal-core.
- Verificación acotada por instrucción del líder (sin suite completa ni gate): otros agentes en paralelo (HYDRO-001) ensucian el árbol; la puerta completa corresponde al cierre del líder.
