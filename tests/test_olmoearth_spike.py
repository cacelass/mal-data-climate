"""Tests DATA-010 (sin red): des-cuantización, máscara, pooling, veredicto e inyección."""

import numpy as np
import pytest

from mal_data_climate.ml.olmoearth_spike import (
    AOI_KUMASI,
    AOIBBox,
    SpikeMetrics,
    TileNotCoveredError,
    decide_verdict,
    dequantize,
    fetch_real_tile,
    main,
    nodata_fraction,
    pool_to_cells,
    probe_connectivity,
    read_tile,
    validate_tile,
)


def _expected(q: float) -> float:
    return float((abs(q) / 127.5) ** 2 * np.sign(q))


def test_dequantize_exact_known_values():
    q = np.array([[[0, 127, -127, 64, -64]]], dtype=np.int8)
    out = dequantize(q)
    for i, v in enumerate([0, 127, -127, 64, -64]):
        assert out[0, 0, i] == pytest.approx(_expected(float(v)), rel=1e-6)
    assert out[0, 0, 1] == pytest.approx((127 / 127.5) ** 2, rel=1e-6)


def test_nodata_mask_and_fraction():
    q = np.full((2, 2, 3), -128, dtype=np.int8)
    q[0, 0] = 10
    assert nodata_fraction(q) == pytest.approx(0.75)
    out = dequantize(q)
    assert np.isnan(out[1, 1]).all()
    assert not np.isnan(out[0, 0]).any()


def test_validate_tile_all_nodata_raises():
    with pytest.raises(TileNotCoveredError):
        validate_tile(np.full((4, 4, 2), -128, dtype=np.int8))


def test_pooling_known_mean_std():
    # 4x4 px, 1 dim, celda 2px -> 4 celdas; valores q conocidos.
    q = np.array([[[0], [127]], [[-127], [64]]], dtype=np.int8)
    q = np.concatenate([q, q], axis=0)
    q = np.concatenate([q, q], axis=1)  # 4x4
    pooled = pool_to_cells(q, cell_px=2)
    vals = np.array([_expected(v) for v in (0, 127, -127, 64)], dtype=np.float32)
    assert pooled.mean.shape == (4, 1)
    assert pooled.mean[0, 0] == pytest.approx(float(vals.mean()), rel=1e-5)
    assert pooled.std[0, 0] == pytest.approx(float(vals.std()), rel=1e-5)
    assert pooled.valid_fraction[0] == pytest.approx(1.0)


def test_pooling_all_nodata_cell_is_nan():
    q = np.zeros((4, 4, 1), dtype=np.int8)
    q[:2, :2] = -128
    pooled = pool_to_cells(q, cell_px=2)
    assert np.isnan(pooled.mean[0, 0])
    assert pooled.valid_fraction[0] == 0.0


def test_aoi_area_bounded():
    bbox = AOIBBox(*AOI_KUMASI)
    assert 0 < bbox.area_km2() <= 2000


def test_verdict_go_when_beats_baseline_real():
    m = SpikeMetrics(emb_r2=0.8, base_r2=0.5, emb_bytes=10**9, base_bytes=10**6, emb_latency_s=1, base_latency_s=1, source="real")
    v = decide_verdict(m)
    assert v.go
    assert v.reasons[0] == "GO"


def test_verdict_go_when_tie_and_cheaper_real():
    m = SpikeMetrics(emb_r2=0.50, base_r2=0.49, emb_bytes=100, base_bytes=200, emb_latency_s=1, base_latency_s=1, source="real")
    assert decide_verdict(m).go


def test_verdict_nogo_when_loses_or_synthetic():
    loses = SpikeMetrics(0.3, 0.5, 100, 200, 1, 1, "real")
    assert not decide_verdict(loses).go
    synthetic = SpikeMetrics(0.9, 0.5, 100, 200, 1, 1, "synthetic")
    v = decide_verdict(synthetic)
    assert not v.go and v.reasons[0] == "NO-GO"


def test_read_tile_injected_fetch_counts_bytes():
    calls = []

    def fake_fetch(bbox, year):
        calls.append((bbox, year))
        return np.zeros((2, 2, 4), dtype=np.int8)

    bbox = AOIBBox(*AOI_KUMASI)
    result = read_tile(fake_fetch, bbox, 2024)
    assert calls == [(bbox, 2024)]
    assert result.bytes_read == 16
    assert result.source == "real"
    assert result.latency_s >= 0


def test_fetch_real_tile_without_backend_raises_literal():
    with pytest.raises(RuntimeError, match="lectura real imposible"):
        fetch_real_tile(AOIBBox(*AOI_KUMASI), 2024)


def test_probe_without_url_is_literal_no_network():
    ok, detail = probe_connectivity(None)
    assert not ok
    assert "sin URL" in detail


def test_main_demo_fallback_synthetic_labelled(capsys):
    assert main(["--demo"]) == 0
    out = capsys.readouterr().out
    assert "LECTURA REAL NO disponible" in out
    assert "store SINTÉTICO etiquetado" in out
    assert "NO-GO" in out
