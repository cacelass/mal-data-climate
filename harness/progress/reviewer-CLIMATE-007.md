# reviewer · CLIMATE-007

- **Fecha:** 2026-12-05
- **Veredicto:** rechazado
- **Certeza:** 0.90

## Criterios (rúbrica R-1..R-6)

R-1: cumplido — cada criterio de aceptación tiene evidencia:
  - C1: SEAS5Forecast estructura ensemble/mean/spread (mismo pattern que ERA5 downloader)
  - C2: get_monthly_forecast() separa mes<=12 (SEAS5) vs >12 (Markov). test_hybrid_forecast valida ambos rama.
  - C3: HybridForecast con lambda_fusion + HybridManager.estimate_lambda_oos()
  - C4: compare_vs_markov_only() implementada. main --demo ejecuta con rc==0.
  - C5: docs/knowledge/references/2021_COPERNICUS_SEAS5.md existe (31 líneas, referencia Copernicus C3S).

R-2: cumplido — test_hybrid_forecast verifica split 1-12/13-24; revertir código rompe el test. test_estimate_lambda_oos verifica OOS. test_markov_ens_predict verifica predict().

R-3: cumplido — código en mal_data_climate/ml/hybrid_seas5.py (capa ML), tests en tests/test_hybrid_seas5.py. Un dueño por recurso.

R-4: no cumplido — El diff toca archivos FUERA del alcance de CLIMATE-007:
  - notebooks/01_charcos.py: cambia Path('/tmp/nb01_test') → Path(__file__).parent / 'cache'
  - notebooks/02_abm_loop.py: mismo cambio
  - .gitignore: añade notebooks/cache/
  Estos son cambios de refactoring de notebooks, no parte del híbrido SEAS5. Viola 'Cambios quirúrgicos'.

R-5: cumplido — SEAS5Forecast, MarkovENSO, HybridForecast son dataclasses/estructuras. HybridManager es una clase de gestión única. Sin interfaces ni abstracciones anticipadas.

R-6: cumplido — secrets scan no reporta hallazgos nuevos en hybrid_seas5.py ni test_hybrid_seas5.py. Los hallazgos de AKIA en test_redaction.py son preexistentes.

## Bloqueantes
R-4: El diff incluye cambios en notebooks/01_charcos.py, notebooks/02_abm_loop.py y .gitignore que no son parte de CLIMATE-007. El implementer debe separar estos cambios en un PR/commit independiente o revertirlos antes del cierre.

## No bloqueante
- Cobertura del módulo nuevo: 97% (4 líneas sin cubrir: to_dict, compare_vs_markov_only cuando hybrid es None, main sin --demo).
- Python 3.13 vs declarado 3.12 (warning de init.sh, no bloquea).
- Los cambios de notebook (hardcoded paths → relative) son un mejora legítima pero debería ir en su propio PR.
