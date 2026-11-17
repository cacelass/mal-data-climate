# implementer · FEAT-001

- **Fecha:** 2026-11-17
- **Veredicto:** ok

Implementado FEAT-001: tabla de features por celda determinista.

Nuevo modulo mal_data_climate/features/cell_features.py: build_cell_features() produce la tabla ghana_cells (27 columnas) con climatologia, estacionales (cv, humid season, month max), topografia, GSW e is_sink (mascara 8-vecinos), oni_mean. sink_mask vectorizada. synthetic_inputs para checkout purgado. build() escribe Parquet+manifest con sha256; make features determinista (verificado sha256 identico entre dos runs).

Fix de fuga en build_features.preprocess_data: split antes de imputacion/encoding/scaler/transformaciones; scaler y encoders ajustados solo con train; transformacion dimensional ajustada en train y aplicada a test; imputation.joblib y log_offsets.joblib guardados para inferencia.

Tests: tests/test_cell_features.py (10 tests) + tests/test_build_features.py (+1 scaler on train). Suite: 318 passed, 30 skipped. make features OK.
