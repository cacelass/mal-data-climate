# reviewer · INT-004

- **Fecha:** 2026-12-15
- **Veredicto:** rechazado
- **Certeza:** 0.90

## Criterios (rúbrica R-1..R-6)
R-1: no cumplido — Evidencia propia: grep/find en ../mal-core (171 ficheros): 0 hits de forcing_interannual, schema_version, parquet, pyarrow, precip_mm, temperature_c, soil_moisture, water_persistence, activation_pred, source_quality, member_id, ForcingRecord, write/read_forcing, mal_data_climate; sin dirs/ficheros *schema*, sin *forcing*/*parquet*/*arrow*; forcing=39 hits y DailyForcing=31, todos del ABM diario en memoria (pool_hydrology.py: rain_mm/temp_c; .hpp: +catchment_factor/evap_scale), construido desde NetCDF diario, no Parquet mensual. Criterio 1 exige diff=0 O diff documentado Y resuelto con bump: hay diff documentado (docs/references/18-int004-alineacion.md, tabla campo a campo vs vecino), pero NO está resuelto ni hay bump (v1.0 intacto, justificadamente: no hay contraparte contra la que resolver). Ausencia verificada ≠ diff 0. Criterio 2 no se cumple: no existe lector de mal-core; el roundtrip propio write_forcing->read_forcing (re-ejecutado: OK rows=2, nodata None) es el lector de ESTE repo (INT-003), no "mal-core o un lector suyo real". Criterio 3 parcial: docs/integration_contract.md §Estado de alineación sí se actualizó (2026-12-15), pero sin versión alineada porque no hay alineación posible. Conclusión explícita: NO acepto "ausencia verificada + diff documentado + propuesta" como cumplimiento de 1-3 tal como están redactados; los criterios exigen contraparte/lector real. Aceptarla exigiría enmendar los criterios (decisión del líder/humano), no reinterpretarlos en la revisión.
R-2: no cumplido — El diff de INT-004 es solo documentación (18-int004-alineacion.md nuevo + §Estado en integration_contract.md): ningún test falla si se revierte. Los 35 tests de tests/test_forcing_export.py verifican el productor INT-003 (propio, re-ejecutados: 35 passed), no este cambio. Un test que importe mal-core sería frágil y no probaría contrato alguno (no hay lector). Si el líder enmienda el alcance a cierre documental, R-2 debería eximirse explícitamente para docs-only.
R-3: cumplido — Arquitectura respetada: mal-core solo leído (git status en mal-core limpio), sin tocar su árbol; en este repo solo docs del contrato y referencia; productor forcing.py intacto (ruff/mypy limpios, no modificado por INT-004).
R-4: cumplido — Alcance INT-004 limitado a 2 ficheros (git diff docs/integration_contract.md; untracked docs/references/18-int004-alineacion.md). Otros ficheros sucios en el árbol (hydrology.py, soilgrids_loader.py, etc.) son de agentes paralelos (HYDRO-001), no de INT-004; no evaluados aquí.
R-5: cumplido — Sin código nuevo ni abstracción anticipada en este repo; la propuesta de schema/lector vive en mal-core y queda como propuesta documental, no como interfaz prematura aquí.
R-6: cumplido — Sin secretos en el diff INT-004 (grep api_key/secret/password/token/private key: 0 hits). Observación no bloqueante: la referencia cita la ruta absoluta /home/.../mal-core en el snippet de evidencia (L4, L37); es ruta de documentación reproducible, no ruta de código ni secreto, pero sería más limpia como ../mal-core relativa.

## Bloqueantes
1. Criterio de aceptación 1 no cumplido: diff documentado sí; resuelto con bump de versión, no (imposible unilateralmente sin contraparte, pero imposible ≠ cumplido). La propia referencia lo declara con honestidad: "Diff = sin contraparte que alinear" y "no es diff = 0".
2. Criterio de aceptación 2 no cumplido: ningún lector real de mal-core lee el Parquet; solo el roundtrip propio de este repo (que además ya estaba cubierto por INT-003).
3. Por tanto INT-004 no puede cerrarse done con los criterios vigentes. El rechazo no es a la calidad de la investigación —cuyas cifras reproduje (171 ficheros, 0 hits de contrato, DailyForcing 31/forcing 39, cell_id solo comentario en aquatic_cohort_bank.cpp:279, Python 2 campos vs C++ 4)— sino al cierre como done.

Para aprobar haría falta una de dos:
(a) mal-core adopta la propuesta (schemas/forcing_interannual.py o export/, dependencia pyarrow, lector que rechace versión/schema/metadatos inválidos, tests con fixture de write_forcing) y se re-ejecuta la alineación en vivo: diff campo a campo = 0 o bump de schema_version según política, roundtrip leído por el lector de mal-core sin errores, y contrato actualizado con la versión alineada; o
(b) el líder/humano enmienda formalmente los criterios de INT-004 en el backlog/spec aceptando "ausencia verificada el 2026-12-15 + diff documentado + propuesta para mal-core" como condición de cierre documental (y exime R-2 por docs-only); con esa enmienda registrada, una re-revisión podría aprobar el diff actual sin cambios de código.

Sin (a) ni (b): mantener INT-004 pending/blocked a la espera de contraparte en mal-core, no done.

## No bloqueante
- Ruta absoluta /home/... en el snippet de evidencia de 18-int004-alineacion.md: preferir ../mal-core relativa.
- Verificación acotada por instrucción del líder (agentes paralelos en el árbol): sin gate/suite completa; evidencia ejecutada por el reviewer: grep/find propios en mal-core, OMP_NUM_THREADS=1 uv run pytest tests/test_forcing_export.py -q -> 35 passed, ruff check y mypy sobre mal_data_climate/export/forcing.py -> limpios, roundtrip propio write/read -> OK (2 filas, nodata None).
- μ.cert 0.9: certeza alta en el veredicto (rechazo por criterios literales imposibles hoy), no en que la feature esté done.
