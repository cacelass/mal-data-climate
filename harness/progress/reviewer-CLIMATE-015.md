# reviewer · CLIMATE-015

- **Fecha:** 2026-12-15
- **Veredicto:** rechazado
- **Certeza:** 0.80

## Criterios (rúbrica R-1..R-6)
R-1: no cumplido — C1 y C3 sí como lógica pipeline sobre fixture: gate en código BiomeLeadGate.allows = CRPSS finito y >0 (seas5_bcsd.py:308-311), degrada a climatología y registra en degraded_leads_by_biome (:386-388, :401); λ OOS por bioma demo savanna 0.7 · semi_arid 0.3 · rainforest 0.8, idénticos a docs:122. PERO veredicto explícito C2/C4: NO cumplidos en su redacción literal ni siquiera como pipeline+fixture. C2 (backlog: CRPSS de precipitación Y de activación por lead 0-6 y bioma): grep activaci|activation = 0 hits en los 3 ficheros; lo único publicado es CRPSS de precipitación sintética (docs:106-120, etiquetado SINTÉTICOS, no demuestra skill real). C4 (uso del dataset público ya corregido): el dataset NO se usó; todo lo ejecutado es SYNTHETIC_FIXTURE (:518, docs:53-60). La interfaz acepta arrays (test de 51 miembros con rng.normal) = compatibilidad de forma, no uso ni ingesta real WDCC (sin lector NetCDF ni fichero real). Pipeline+fixture honestos y etiquetados ≠ criterios 2/4 cumplidos.
R-2: cumplido — tests/test_seas5_bcsd.py: 17 passed (OMP=1). Hay tests que fallan si se revierte: gate degrada y registra (test_fuse_gate_degrades_biome_lead_to_climatology), λ elige componente perfecto λ=1/0, CRPSS decae y semi_arid L6 ≤0 (demo/doc: -0.37, reportado tal cual, no recortado).
R-3: cumplido — código nuevo donde toca (mal_data_climate/ml/seas5_bcsd.py), reutiliza ENS-001 (enso_scenarios), tests/ y docs/references/19-seas5-bcsd.md. Un dueño por recurso.
R-4: cumplido — git status acotado: solo los 3 ficheros nuevos de esta feature (??), sin reformateos ni cambios fuera de alcance en esas rutas.
R-5: cumplido — sin abstracción anticipada: funciones concretas; BiomeLeadGate/FusedForecast/SyntheticBcsdFixture son contenedores de resultado/gate/fixture, no interfaces con una sola implementación.
R-6: cumplido (acotado) — grep /home/|password|secret|api_key|token en los 3 ficheros: sin hits; solo URL pública del WDCC. Scan completo no ejecutado por instrucción de verificación acotada (sin suite ni gate, agentes paralelos).

## Bloqueantes
1. Criterio 4 / dato real: aprobaré si se obtiene acceso WDCC (credenciales, decisión humana), se descargan arrays BCSD reales acotados y entran por la interfaz sin cambiarla, recomputando λ/gate y publicando CRPSS real. Alternativa: enmienda formal del líder/humano que rebaje C2/C4 a alcance pipeline+fixture+sonda, con feature follow-up para datos reales, y re-revisión contra criterios enmendados.
2. Criterio 2 / activación: publicar CRPSS de precipitación Y de activación (lead 0-6 × bioma, definiendo activación según convención del repo), o enmendar el criterio eliminando activación.
Sin esto, marcar done declararía dataset público usado y skill CRPSS real no demostrados.

## No bloqueante
- λ y gate se estiman/evalúan sobre los mismos casos hindcast (sin split temporal): al llegar datos reales, split/cross-fit antes de etiquetarlo OOS estricto.
- Referencia CRPSS = climatología puntual y emparejamiento m mod M: ya declaradas en limitaciones (docs:185-207).
- Feature sigue pending en backlog y current.md corresponde a INT-005 (paralelo); el líder la abre al cerrar. Esta revisión fue acotada por instrucción.

## Evidencia ejecutada en esta sesión
- OMP_NUM_THREADS=1 uv run pytest tests/test_seas5_bcsd.py -q → 17 passed in 20.90s
- uv run ruff check mal_data_climate/ml/seas5_bcsd.py tests/test_seas5_bcsd.py → All checks passed!
- uv run mypy --strict mal_data_climate/ml/seas5_bcsd.py → Success: no issues found in 1 source file
- --demo → tablas CRPSS/λ/degradados idénticas a docs: savanna L6 0.52, semi_arid L6 -0.37, rainforest L6 0.56; λ 0.7/0.3/0.8
- --probe-wdcc → WDCC requiere login para descargar (https://www.wdc-climate.de/ui/entry?acronym=SEAS5-BCSD, HTTP 200): 'Please login to check permission and download options' (downloadInfo=null sin sesión)
