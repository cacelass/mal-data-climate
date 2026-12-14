# reviewer · INT-003

- **Fecha:** 2026-12-14
- **Veredicto:** aprobado
- **Certeza:** 0.82

## Criterios (rúbrica R-1..R-6)
R-1: cumplido con limitación documentada — Exportador, campos y metadatos verificados en código/tests; ../mal-core accesible sin schemas/ ni referencias a forcing_interannual (grep none), docs/integration_contract.md:132-142 lo declara honestamente y deja la verificación en vivo pendiente con bump si difiere. No se pudo alinear contra un schema consumidor inexistente.
R-2: cumplido — tests/test_forcing_export.py: `OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 uv run pytest tests/test_forcing_export.py -q` → 35 passed. Los tests importan mal_data_climate.export.forcing y cubren rangos/NaN/duplicados/roundtrip; revertir el módulo rompe la colección y revertir la validación rompe los casos parametrizados.
R-3: cumplido — código en mal_data_climate/export/, solo stdlib+pyarrow, cero imports de mal_core (solo menciones documentales), sin lógica epidemiológica.
R-4: cumplido — alcance limitado a export/__init__.py, export/forcing.py, tests/test_forcing_export.py, docs/integration_contract.md (nuevos); pyproject verificado aparte: pyarrow sigue en dependencies core (PACK-001).
R-5: cumplido — dataclasses y funciones concretas, sin interfaces/protocolos con una sola implementación; MemberTrajectory es portador de datos con invariante de miembro, no abstracción especulativa.
R-6: cumplido (acotado) — grep en los 4 ficheros sin secretos ni rutas absolutas (/home/, tokens, claves): none. Sin ejecución de suite completa/gate por instrucción acotada del líder (otros agentes en paralelo); gate queda para el cierre.

Evidencia extra reviewer (probe independiente):
- activation_pred=1.5 rechazado ValueError; precip_mm=NaN rechazado, None preservado como null
- escritura atómica: sin *.part residuales tras write_forcing; metadatos tras roundtrip = 12 claves REQUIRED (schema_version=1.0, config_hash coincide)
- ruff check mal_data_climate/export/ tests/test_forcing_export.py → All checks passed
- mypy --strict mal_data_climate/export/ → Success: no issues found in 2 source files
- pyarrow en core: tomllib → ['pyarrow'], pyarrow_in_core True

## Bloqueantes
Ninguno dentro del alcance acotado.

## No bloqueante
- C1 solo puede cerrarse como cumplido-con-limitación: mal-core no expone aún schemas/lector, así que la alineación en vivo y la lectura desde mal-core quedan pendientes según docs/integration_contract.md:138-142. μ.cert=0.82 refleja esa incertidumbre externa, no fallos del artefacto.
- Gate completo/init.sh no ejecutado en esta revisión por instrucción expresa de verificación acotada con agentes en paralelo; el líder debe ejecutarlo al cerrar.
