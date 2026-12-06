# implementer · GLOBAL-011

- **Fecha:** 2026-12-06
- **Veredicto:** ok

GLOBAL-011: descarga por frente epidemico implementado.\n\nNuevo modulo mal_data_climate/ml/epidemic_frontier.py:\n- Node: id, lat, lon, status, risk, uncertainty, connected_from, is_closed\n- FrontierConfig: threshold, max_requests\n- ManifestEntry: node_id, reason, timestamp\n- EpidemicFrontierDownloader: build_connectivity, is_reachable_from_active, get_download_queue, download_node, simulate_download, save_manifest\n- simulate_download: BFS desde seeds, filtra cerrados, respeta threshold y max_requests, reporta ahorro vs bbox\n\ntests/test_epidemic_frontier.py: 12 tests (serialization, is_closed, priority, connectivity, queue filters closed/reachable/threshold, download counts, simulate savings, no closed requests, manifest order, demo).\n\nSuite: 483 passed, 30 skipped. Lint y typecheck verdes.
