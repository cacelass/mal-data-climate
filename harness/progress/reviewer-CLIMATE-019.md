# reviewer · CLIMATE-019

- **Fecha:** 2026-12-15
- **Veredicto:** aprobado
- **Certeza:** 0.90

## Criterios (rúbrica R-1..R-6 + R-7)
R-1: cumplido — (1) PROXY_LABEL/NORTH_BOX 5-10N/SOUTH_BOX 10S-5S 40-15W dentro de 40W-20E/10S-10N, etiquetado proxy truncado no AMM/SSTID en módulo y doc 24; (2) reproducción --real: walk-forward expansivo train<Y, test 2001-2020 n=20/banda, CRPSS vs climatología y Δ vs atl3_oni tal cual; (3) atl3_oni_posneg y atl3_oni_interaction en el mismo walk-forward; (4) gate en código GATE_MIN_DELTA_CRPSS=0.02/GATE_SAVANNA_MIN_DELTA=-0.02 con decisión en doc 24. Resultado negativo completo CUMPLE el contrato: el criterio es adoptar solo si supera el gate pre-registrado; al no superarlo ningún candidato, no adoptar y reportar es el entregable correcto, no un fallo.
R-2: cumplido — 15 tests en tests/test_atlantic_gradient.py pasan; si se revierte el módulo desaparecen/fallan. Tests mordientes: test_gate_boundaries (umbrales inclusivos y veto savanna), test_expanding_anomalies_never_use_target_year_onwards y test_predictors_for_split_future_sst_perturbation_no_leakage (perturbación de futuro no cambia predictores/climatología/z), test_walk_forward_synthetic_models_and_gate.
R-3: cumplido — código nuevo en mal_data_climate/ml/atlantic_gradient.py reutilizando eani_cani (ATL3_BOX, box_mean_anomaly, load_oistt_monthly), evaluation.hindcast (crps_gaussian/crps_skill) y evaluation.real_data (align_enso/load_real_precip); un solo módulo dueño, sin tocar dueños ajenos.
R-4: cumplido — solo 3 ficheros nuevos de la feature (módulo, test, doc 24; resto del git status es de agentes paralelos CLIMATE-020/DATA-012, no tocado). Sin barrido: MODEL_NAMES enumera exactamente los 5 pre-registrados, design_row rechaza cualquier otro modelo, loops solo sobre MODEL_NAMES/CANDIDATE_MODELS (grep sin itertools/product/grid-search).
R-5: cumplido — sin interfaces/protocolos nuevos ni abstracción anticipada; funciones concretas del experimento y reutilización de maquinaria existente. La fixture sintética va etiquetada como demo/test, no como evidencia.
R-6: cumplido — grep acotado en módulo y test sin secretos ni rutas absolutas hardcodeadas (rutas derivadas vía default_sst_path/default_cache_dir); no se corrió el scan completo de agentes por la instrucción de verificación acotada del líder.
R-7: cumplido — reproducción --real coincide celda a celda con la tabla de doc 24 (p.ej. incumbente +0.0598/+0.1216/+0.0409; G_DJF -0.0245/+0.0306/+0.0703; posneg veto savanna -0.0263) y las 4 líneas del gate reproducen NO adoptado.

## Evidencia ejecutada en esta sesión (acotada, sin suite completa ni gate general por instrucción)
- OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 uv run pytest tests/test_atlantic_gradient.py -q -> 15 passed in 3.16s
- uv run ruff check mal_data_climate/ml/atlantic_gradient.py tests/test_atlantic_gradient.py -> All checks passed!
- uv run mypy --strict mal_data_climate/ml/atlantic_gradient.py tests/test_atlantic_gradient.py -> Success: no issues found in 2 source files
- uv run python -m mal_data_climate.ml.atlantic_gradient --real -> tabla idéntica a doc 24; gate: atl3_oni_g_djf/atl3_oni_g_mam/atl3_oni_posneg/atl3_oni_interaction todos NO adoptado -> ningún predictor adoptado, se mantiene atl3_oni

## Bloqueantes
(vacío)

## No bloqueante
- Verificación acotada por instrucción: sin init.sh/gate general ni suite completa (agentes paralelos en el árbol); μ.cert 0.90 refleja esa cota, no una duda sobre lo reproducido.
- Typo interno delta_crpps_vs_incumbent consistente en módulo/tests; cosmético.
