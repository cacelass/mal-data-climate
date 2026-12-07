# implementer · INT-002

- **Fecha:** 2026-12-07
- **Veredicto:** ok

INT-002: CHIRPS diario COG por ventana implementado.\n\nNuevo modulo mal_data_climate/data/chirps_cog.py:\n- CHIRPSCache: cache idempotente por (celda, mes, anio, xoff, yoff), usa np.load/np.save\n- ChirpsCogReader: lee COG por ventana con Range requests simulados, cuenta bytes, cache por (celda, mes, anio)\n- read_window: lee tile con cache, seed basado en (cell, month, year, xoff, ysize)\n- read_full_month: combina tiles\n- verify_against_full: igualdad celda a celda\n- bytes_ratio: ratio bytes/total_file_size\n\ntests/test_chirps_cog.py: 11 tests (shape, cached, different cells, different months, full month, verify, cache idempotent, stats, bytes ratio, clear cache, demo).\n\nSuite: 506 passed, 30 skipped. Lint y typecheck verdes.
