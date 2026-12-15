"""Tests EMB-001 (SIN red): UTM puro, ventana, stats-pooling, lector inyectable,
split espacial por bloques, puerta Δ>=0.03 y demo offline. La lectura real
solo se ejercita en el demo/manual, nunca aquí."""

import numpy as np
import pytest

from mal_data_climate.ml.olmoearth_real import (
    AOI_KUMASI,
    GATE_DELTA_AUC,
    STORE_URL,
    AOIBBox,
    auc_score,
    baseline_features_real,
    block_ids,
    decide_verdict_real,
    fetch_real_window,
    main,
    read_bounded,
    run_evaluation,
    spatial_folds,
    stats_pool,
    stats_table,
    utm_forward,
    utm_zone_for_lon,
    window_for_bbox,
)
from mal_data_climate.ml.olmoearth_spike import TileNotCoveredError


def _expected(q: float) -> float:
    return float((abs(q) / 127.5) ** 2 * np.sign(q))


# ---------------- UTM puro y ventana ----------------


def test_utm_zone():
    assert utm_zone_for_lon(-1.85) == 30
    assert utm_zone_for_lon(-1.40) == 30
    assert utm_zone_for_lon(0.5) == 31
    assert utm_zone_for_lon(-93.30) == 15
    assert utm_zone_for_lon(179.9) == 60
    assert utm_zone_for_lon(-179.9) == 1
    with pytest.raises(ValueError):
        utm_zone_for_lon(181.0)


def test_utm_forward_central_meridian_equator():
    # Zona 30: meridiano central -3; ecuador -> (500000, 0) exacto por construcción.
    x, y = utm_forward(-3.0, 0.0, 30)
    assert x == pytest.approx(500000.0, abs=1e-6)
    assert y == pytest.approx(0.0, abs=1e-6)


def test_utm_forward_kumasi_plausible():
    x, y = utm_forward(-1.625, 6.675, 30)
    assert 640_000 < x < 660_000  # ~1.375° al este del MC (-3°) a lat 6.7
    assert 730_000 < y < 750_000  # ~6.675° de arco meridiano


def test_window_for_bbox_orders_and_clips():
    # Rejilla ficticia 1000x1000 de 10 m (10x10 km) centrada en Kumasi: el AOI
    # (50x39 km) se recorta por clip a la rejilla y la ventana no queda vacía.
    cx, cy = utm_forward(-1.625, 6.675, 30)
    transform = (10.0, 0.0, cx - 5_000.0, 0.0, -10.0, cy + 5_000.0)
    bbox = AOIBBox(*AOI_KUMASI)
    win = window_for_bbox(bbox, 30, transform, (1000, 1000))
    assert win.zone == 30
    assert 0 <= win.row0 < win.row1 <= 1000
    assert 0 <= win.col0 < win.col1 <= 1000
    assert (win.col1 - win.col0) <= 1000 and (win.row1 - win.row0) <= 1000


def test_window_for_bbox_width_matches_bbox():
    # Grid ficticio grande y centrado en Kumasi: ancho/alto en px ~ bbox/10 m.
    cx, cy = utm_forward(-1.625, 6.675, 30)
    transform = (10.0, 0.0, cx - 100_000.0, 0.0, -10.0, cy + 100_000.0)
    win = window_for_bbox(AOIBBox(*AOI_KUMASI), 30, transform, (20_000, 20_000))
    # 0.45° lon @6.7 ~ 49.6 km; 0.35° lat ~ 38.7 km (tolerancia por esquinas UTM).
    assert 4400 < (win.col1 - win.col0) < 5600
    assert 3400 < (win.row1 - win.row0) < 4400
    assert win.row0 < win.row1 and win.col0 < win.col1


def test_store_url_is_the_public_ai2_one():
    assert STORE_URL == "s3://olmoearth/olmoearth-v1-3-embeddings/embeddings.zarr"


# ---------------- Stats-pooling ----------------


def test_stats_pool_known_min_max_mean_std():
    q = np.array([[[0], [127]], [[-127], [64]]], dtype=np.int8)
    q = np.concatenate([q, q], axis=0)
    q = np.concatenate([q, q], axis=1)  # 4x4, celda 2px -> 4 celdas idénticas
    pooled = stats_pool(q, cell_px=2)
    vals = np.array([_expected(v) for v in (0, 127, -127, 64)], dtype=np.float32)
    assert pooled.mean.shape == (4, 1)
    assert pooled.minimum[0, 0] == pytest.approx(float(vals.min()))
    assert pooled.maximum[0, 0] == pytest.approx(float(vals.max()))
    assert pooled.mean[0, 0] == pytest.approx(float(vals.mean()))
    assert pooled.std[0, 0] == pytest.approx(float(vals.std()))
    assert pooled.valid_fraction[0] == pytest.approx(1.0)
    assert pooled.grid_shape == (2, 2)


def test_stats_pool_nodata_cell_nan_and_mixed_ignores_nan():
    q = np.zeros((4, 4, 1), dtype=np.int8)
    q[:2, :2] = -128  # celda (0,0) todo nodata
    q[2, 2] = -128  # un píxel nodata en la celda (1,1): debe ignorarse
    pooled = stats_pool(q, cell_px=2)
    assert np.isnan(pooled.mean[0, 0]) and np.isnan(pooled.minimum[0, 0])
    assert pooled.valid_fraction[0] == 0.0
    # celda (1,1): 3 píxeles en 0 -> media 0 sin el nodata contaminando
    assert pooled.mean[3, 0] == pytest.approx(0.0)
    assert pooled.valid_fraction[3] == pytest.approx(0.75)


def test_stats_pool_all_nodata_raises_coverage():
    with pytest.raises(TileNotCoveredError):
        stats_pool(np.full((4, 4, 2), -128, dtype=np.int8), cell_px=2)


def test_stats_table_shape_is_4x_dims():
    pooled = stats_pool(np.zeros((4, 4, 3), dtype=np.int8), cell_px=2)
    assert stats_table(pooled).shape == (4, 12)


# ---------------- Lector acotado inyectable (sin red) ----------------


def test_read_bounded_counts_fetch_bytes_and_latency():
    calls = []

    def fake_fetch(bbox, year, bands):
        arr = np.zeros((4, 4, bands), dtype=np.int8)
        calls.append((bbox, year, bands, int(arr.nbytes)))
        return arr, int(arr.nbytes)

    bbox = AOIBBox(*AOI_KUMASI)
    read = read_bounded(fake_fetch, bbox, 2024, bands=8)
    assert calls == [(bbox, 2024, 8, 128)]
    assert read.bytes_read == 128
    assert read.source == "real"
    assert read.latency_s >= 0
    assert read.data_q.shape == (4, 4, 8)


def test_read_bounded_all_nodata_is_not_covered():
    def fake_fetch(bbox, year, bands):
        arr = np.full((2, 2, 2), -128, dtype=np.int8)
        return arr, int(arr.nbytes)

    with pytest.raises(TileNotCoveredError):
        read_bounded(fake_fetch, AOIBBox(*AOI_KUMASI), 2024, bands=2)


def test_fetch_real_window_empty_url_literal():
    with pytest.raises(RuntimeError, match="sin URL"):
        fetch_real_window(AOIBBox(*AOI_KUMASI), 2024, url="")


def test_fetch_real_window_missing_backend_literal(monkeypatch):
    import mal_data_climate.ml.olmoearth_real as mod

    monkeypatch.setattr(mod, "_missing_backends", lambda: ["zarr", "obstore"])
    with pytest.raises(RuntimeError, match="backend Zarr ausente"):
        fetch_real_window(AOIBBox(*AOI_KUMASI), 2024)


# ---------------- Métricas y split espacial ----------------


def test_auc_known_values():
    y = np.array([0, 0, 1, 1])
    assert auc_score(y, np.array([0.1, 0.2, 0.8, 0.9])) == pytest.approx(1.0)
    assert auc_score(y, np.array([0.9, 0.8, 0.2, 0.1])) == pytest.approx(0.0)
    assert auc_score(y, np.array([0.5, 0.5, 0.5, 0.5])) == pytest.approx(0.5)
    assert np.isnan(auc_score(np.ones(4, dtype=np.int64), np.arange(4.0)))


def test_spatial_folds_never_split_a_block():
    coords = np.array([(r, c) for r in range(10) for c in range(10)], dtype=np.int64)
    folds = spatial_folds(coords, n_folds=5, block=2, seed=0)
    bids = block_ids(coords, block=2)
    fold_of = {}
    covered = []
    for k, te in enumerate(folds):
        covered.extend(te.tolist())
        for b in np.unique(bids[te]):
            assert fold_of.setdefault(int(b), k) == k  # bloque entero en un fold
    assert sorted(covered) == list(range(100))  # partición completa y disjunta
    assert len(folds) == 5


def test_baseline_features_real_shape():
    rng = np.random.default_rng(0)
    dem = 300.0 + rng.normal(0, 20, size=(8, 8))
    x = baseline_features_real(dem, cell_px=4)
    assert x.shape[0] == 4  # 2x2 celdas
    assert x.shape[1] >= 4  # spike (4) [+ pendiente Horn y TWI RES-001 si scipy]
    assert np.isfinite(x).all()


def test_run_evaluation_deterministic_fields():
    r1, v1 = run_evaluation(seed=0)
    r2, v2 = run_evaluation(seed=0)
    assert r1.delta_auc_spatial == pytest.approx(r2.delta_auc_spatial)
    assert r1.n_cells == 100
    assert r1.gap_random_minus_spatial == pytest.approx(r1.delta_auc_random - r1.delta_auc_spatial)
    # fuente sintética: jamás GO aunque el Δ supere la puerta (es DATA-010 lo que se prueba)
    assert not v1.go
    assert v1.reasons[0] == "NO-GO"
    assert any("sintética" in r for r in v1.reasons)


def test_decide_verdict_real_gate():
    assert decide_verdict_real(GATE_DELTA_AUC, "real").go  # >= umbral exacto: GO
    assert decide_verdict_real(0.03, "real").go
    assert not decide_verdict_real(0.029, "real").go
    assert not decide_verdict_real(0.5, "synthetic").go  # sintético nunca autoriza adopción
    assert not decide_verdict_real(float("nan"), "real").go
    v = decide_verdict_real(0.01, "real")
    assert v.reasons[0] == "NO-GO" and "< umbral" in " ".join(v.reasons)


# ---------------- Demo offline / inyectado ----------------


def test_main_demo_no_real_fallback_labelled(capsys):
    assert main(["--demo", "--no-real"]) == 0
    out = capsys.readouterr().out
    assert "store SINTÉTICO etiquetado" in out
    assert "ΔAUC espacial" in out
    assert "gap random-espacial" in out
    assert "NO-GO" in out


def test_main_demo_injected_fetch_real_path(capsys):
    def fake_fetch(bbox, year, bands):
        arr = np.arange(4 * 4 * bands, dtype=np.int8).reshape(4, 4, bands)
        return arr, int(arr.nbytes)

    assert main(["--demo"], fetch=fake_fetch) == 0
    out = capsys.readouterr().out
    assert "LECTURA REAL ok" in out
    assert "bytes_leidos=1024" in out  # 4x4x64 int8 del fake inyectado
