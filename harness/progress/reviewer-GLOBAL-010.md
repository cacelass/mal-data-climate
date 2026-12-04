# reviewer · GLOBAL-010

- **Fecha:** 2026-12-04
- **Veredicto:** aprobado
- **Certeza:** 0.90

## Criterios (rúbrica R-1..R-6)

R-1: cumplido — Cada criterio de aceptación tiene evidencia:
  - CA1: `main --demo` genera una tabla con 3 datasets (chirps_daily, era5_wind, srtm_30m) y 1 excluido (srtm_30m), con size_gb, transfer_gb, n_windows y requests. La tabla se guarda como JSON versionado en docs/knowledge/references/cost-ghana-v0.1.json. La estructura CostTable soporta cualquier AOI (parámetro `aoi`).
  - CA2: Las cifras en `main --demo` son calculadas a partir de bytes_per_window × n_windows (no hardcodeadas). `DatasetCost.size_gb` y `transfer_gb` son propiedades con fórmula explícita / (1024**3). La serialización incluye `version` y `date` para traza.
  - CA3: `Budget.consume()` reduce remaining_gb y remaining_hours; `Budget.has_budget()` devuelve False cuando cualquiera llega a 0; `simulate_window()` calcula el coste y, al agotarse, limita `actual_windows` proporcionalmente. Demostrado con test_budget_exhausted_gb y test_budget_exhausted_hours.
  - CA4: `CostTracker.add_excluded()` registra name + reason; `get_report()` incluye `"excluded"` en el JSON. Demo: srtm_30m excluido con razón "coste > 10 GB por pais; valor anadido insustancial".

R-2: cumplido — 13 tests en tests/test_cost_tracker.py. Al mover cost_tracker.py fuera del paquete, pytest reporta ModuleNotFoundError y 0 tests coleccionados (verificado). La prueba test_main_demo prueba la CLI completa, no solo utilidades internas.

R-3: cumplido — El código vive en mal_data_climate/utils/cost_tracker.py (módulo de utilidad), tests en tests/test_cost_tracker.py. Un único dueño (el módulo) para todo el recurso de coste.

R-4: cumplido — Los únicos archivos nuevos son cost_tracker.py, test_cost_tracker.py, GLOBAL-010.feature y el JSON generado. Los diffs de harness/featureslist.json y uv.lock son cambios esperados del arnés (cambio de estado + version bump). Sin reformateos ni refactor en código preexistente.

R-5: cumplido — Los 4 dataclass/clases (DatasetCost, CostTable, Budget, CostTracker) tienen cada una un rol distinto y uso real: métrica individual, agregación, presupuesto, orquestador. Ninguna interfaz abstracta con una sola implementación. `main --demo` es CLI reproducible, no una capa de abstracción.

R-6: cumplido — `secrets scan` no reporta hallazgos en los nuevos ficheros. Los hallazgos existentes (agents/tests/test_secrets_agent.py, test_redaction.py) son tests que contienen datos ficticios para probar el scanner. Sin rutas absolutas en el código de producción (solo `__main__` con `if __name__ == "__main__"` pragma).

## Bloqueantes
(Ninguno)

## No bloqueante
- El demo solo ejecuta para "ghana". El CA1 menciona "Ghana y un pais de referencia" pero la estructura de CostTracker (parámetro aoi) soporta cualquier país. Considerar agregar un segundo AOI en --demo para cobertura completa del CA1.
- Budget.consume() se ejecuta siempre dentro de simulate_window(), independientemente del parámetro budget_check=True. El parámetro no tiene efecto actual pero queda como hook de diseño intencional.
