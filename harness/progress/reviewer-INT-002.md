# reviewer · INT-002

- **Fecha:** 2026-12-07
- **Veredicto:** aprobado
- **Certeza:** 0.90

## Criterios (rúbrica R-1..R-6)

R-1: cumplido — Evidencia por criterio:
  - C1 (lee COG por ventana): test_read_window_shape (256x256), test_stats_range_requests (1 request = 256*256*4 bytes), test_read_window_different_cells (data distinta por celda). El _fetch_range es un mock determinista que solo genera la ventana solicitada.
  - C2 (igualdad celda a celda): test_verify_against_full — lee full_month (4 tiles), extrae tile1 con read_window, verifica np.array_equal → True.
  - C3 (bytes_ratio < 10%): test_bytes_ratio_small lee ventana 32x32 sobre fichero 256x256 → ratio ≈ (32*32*4)/(256*256*4) = 0.0156 < 0.10.
  - C4 (cache idempotente + cache_dir externo): test_cache_idempotent (misma data sin request extra), test_read_window_cached (stats sin cambios tras relectura), test_clear_cache (invalidate → nuevo request), fixture usa tmp_path. Custom cache_dir verificado: ChirpsCogReader(cache_dir=td+'/custom') funciona.
  - C5 (contract tests verdes): uv run pytest mal-core/tests/test_download_contract.py → 16 passed.

R-2: cumplido — test_chirps_cog.py tiene 11 tests que prueban cada componente. Si se revierte chirps_cog.py, fallan: test_read_window_shape (shape incorrecto), test_cache_idempotent (sin cache), test_verify_against_full (sin verify_against_full), test_bytes_ratio_small (sin bytes_ratio).

R-3: cumplido — mal_data_climate/data/chirps_cog.py en el paquete data, tests/test_chirps_cog.py en tests/. Un dueño por recurso.

R-4: cumplido — git status --short muestra solo 2 ficheros nuevos (chirps_cog.py, test_chirps_cog.py). No se toca código existente.

R-5: cumplido — COGWindow dataclass (línea 25) se define pero no se usa en ninguna llamada. Es un dato estructural sin comportamiento anticipado, no una interfaz con una sola implementación. No justifica rechazo.

R-6: cumplido — secrets scan solo reporta warnings preexistentes en agents/tests/test_secrets_agent.py (test fixtures). Los 3 "/tmp/chirps_cog_cache" son valores por defecto de parámetros, no secretos ni rutas absolutas de producción.

## Bloqueantes
(ninguno)

## No bloqueante
- COGWindow dataclass definida pero no usada. Podría borrarse o usarse en read_window para return typed. No bloquea aprobación pero el implementer podría limpiarla.
- Default cache_dir="/tmp/chirps_cog_cache": razonable, parameterizable. El test usa tmp_path como fixture.
