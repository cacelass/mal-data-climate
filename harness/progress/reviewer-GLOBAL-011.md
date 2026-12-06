# reviewer · GLOBAL-011

- **Fecha:** 2026-12-06
- **Veredicto:** aprobado
- **Certeza:** 0.95

## Criterios (rúbrica R-1..R-6)

R-1: cumplido — cada criterio de aceptación tiene test y código correspondiente:
  - C1: `get_download_queue()` filtra cerrados, reachability y threshold; `simulate_download()` hace BFS desde seeds y respeta max_requests (línea 178). Tests: `test_get_download_queue_filters_closed`, `test_get_download_queue_requires_reachability`, `test_get_download_queue_respects_threshold`.
  - C2: `is_closed` = cases==0 y len(connected_from)==0; `download_node()` rechaza cerrados (línea 153); test `test_simulate_download_no_closed_requests` marca nodos cerrados y verifica que no aparecen en `dl.downloaded_nodes`.
  - C3: `savings_pct = ((total_bbox_requests - request_count) / total_bbox_requests * 100)` (línea 200); `--demo` reporta 15% en caso sintetico de 20 nodos.
  - C4: `ManifestEntry` con node_id, reason ("seed"/"connected"/"high_priority"), timestamp; `test_manifest_order` verifica entradas con razones correctas.

R-2: cumplido — 12 tests nuevos en `tests/test_epidemic_frontier.py`. Si se revierte `epidemic_frontier.py`, todos fallan por ImportError. Los tests cubren la lógica central (is_closed, queue filtering, simulate_download, manifest).

R-3: cumplido — `mal_data_climate/ml/epidemic_frontier.py` vive en el paquete ml/ (junto a climate_model.py, exploration.py, etc.), test en tests/. Sin tocar otros módulos.

R-4: cumplido — dos archivos nuevos (epidemic_frontier.py + test_epidemic_frontier.py + features/GLOBAL-011.feature). Sin reformateos ni refactors en código preexistente.

R-5: cumplido — clases concretas: Node, FrontierConfig, ManifestEntry, EpidemicFrontierDownloader. to_dict()/from_dict() son serialización práctica, no interfaces abstractas. Una sola implementación.

R-6: cumplido — `secrets scan` no detecta hallazgos en los nuevos archivos. Las rutas usan pathlib.Path (parámetro), no absolutas hardcodeadas.

## Bloqueantes
(ninguno)

## No bloqueante
- typecheck falla en tests/test_notebooks.py (archivo preexistente, no afecta esta feature).
- Cobertura del nuevo módulo: 93% (11 líneas sin cubrir — mayormente la rama else de main() y la serialización de ManifestEntry, sin impacto en la lógica central).
