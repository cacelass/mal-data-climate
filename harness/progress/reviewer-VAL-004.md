# reviewer · VAL-004

- **Fecha:** 2026-12-16
- **Veredicto:** aprobado
- **Certeza:** 0.95

## Criterios (rúbrica R-1..R-6)
R-1: cumplido — los 5 criterios de aceptación comprobados ejecutando, no leyendo: `uv run python -m mal_data_climate.evaluation.real_split` da split train 228 meses (2000-01..2018-12) / eval 72 (2019-01..2024-12), missing_months=[] y 0 imputados, 17 orígenes (paso 3), n=255, S global -0.1004 IC95 [-0.1257,-0.0662], 15 celdas banda×horizonte, PIT no uniforme, comparación VAL-003 (-0.0532, re-run -0.0663 doc 26) y gate_conclusion_changed=False. Caché CHIRPS .npy + ONI real; LOCF solo-pasado y filter_imputed_cases reutilizados de real_data si hubiera huecos.
R-2: cumplido — `OMP_NUM_THREADS=1 uv run pytest tests/test_real_split.py -q` → 15 passed in 6.64s, incluido `test_perturbing_future_does_not_change_origin_forecast` (perturba precipitación +500 y ENSO 3.0 desde el primer origen: los 15 pronósticos del origen no cambian). Revertir el cambio elimina el módulo y los 15 tests fallan.
R-3: cumplido — código en `mal_data_climate/evaluation/` junto a hindcast.py/real_data.py/walk_forward.py (sin modificarlos), tests en `tests/` (convención del repo, 81 ficheros), doc en `docs/references/27`. Un dueño por recurso: no escribe en `data/` ni en `models/` (única escritura: `--out`, por defecto None).
R-4: cumplido — `git status --short` muestra solo 3 ficheros nuevos (?? real_split.py, test_real_split.py, 27-split-literal.md); sin reformateos ni refactors de código ajeno.
R-5: cumplido — funciones concretas y pequeñas, sin interfaces/ABCs con una sola implementación; el CLI `main` es el único punto de escritura opcional.
R-6: cumplido — sin secretos ni rutas absolutas: grep de /home|password|secret|api_key|token vacío; las rutas se derivan de `Path(__file__).resolve().parents[2]`.

## Evidencia ejecutada
- `OMP_NUM_THREADS=1 uv run pytest tests/test_real_split.py -q` → 15 passed in 6.64s (sin skips: data/ presente).
- `uv run ruff check mal_data_climate/evaluation/real_split.py tests/test_real_split.py` → All checks passed.
- `uv run mypy --strict mal_data_climate/evaluation/real_split.py` → Success: no issues found in 1 source file.
- Reproducción real: doc 27 coincide valor a valor, al menos skill global (-0.1004, IC [-0.1257,-0.0662], n=255) y bandas (coastal h1 -0.0218; savanna h24 -0.3029).
- Anti-fuga en código: `run_hindcast` ajusta con `values[:origin]`/`dates[:origin]`; `generate_origins` arranca en min_train=228 → primer origen 2019-01 con train exacto 2000-01..2018-12.
- Datos intactos: oni.csv sha256 b792b7b2… = manifest; caché CHIRPS 528 .npy (1981-2024) + bbox [-3.5, 4.5, 1.5, 11.5]; ningún fichero ERA5 en data/raw (confirma que es la única pieza pendiente de VAL-001).

## Bloqueantes
(vacío)

## No bloqueante
- VAL-004 no está en `harness/featureslist.json` (pending; el líder la abre al cerrar): el informe se guarda pero no hay review_rounds que incrementar.
- El skill empeora (-0.1004 vs -0.0532 de VAL-003) sin cambiar la conclusión del gate: refuerza la degradación a climatología.
- `data/raw/` no está versionado en git: la integridad de datos se comprobó contra manifest y sha256, no con `git diff`.
