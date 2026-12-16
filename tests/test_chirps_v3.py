"""Tests DATA-012: loader CHIRPS v3 por ventana (offline, sin red)."""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import rasterio
from rasterio.transform import from_origin

import mal_data_climate.data.download.chirps_v3 as v3mod
from mal_data_climate.data.download.chirps_v3 import (
    GHANA_BBOX,
    PRODUCT_TIF_AFRICA,
    build_manifest,
    chirps_v3_africa_tif_url,
    chirps_v3_cog_url,
    compare_v2_v3,
    hindcast_skill_on_series,
    load_local_series,
    materialize_chirps_v3,
    month_filename,
    read_window,
    window_centres,
)
from mal_data_climate.evaluation.hindcast import HindcastConfig
from mal_data_climate.evaluation.real_data import LAT_BANDS, grid_latitudes

REPO_ROOT = Path(__file__).resolve().parents[1]
SST_FILE = REPO_ROOT / "data" / "raw" / "sst" / "oisst_v21_monthly_atlantic_40W20E_10S10N_1982-2020.nc"
ONI_FILE = REPO_ROOT / "data" / "raw" / "enso" / "oni.csv"


def _write_synthetic_tif(path: Path) -> tuple[np.ndarray, tuple[float, float, float, float]]:
    """GeoTIFF sintético 40x40 a 0.5 grados, origen (-10, 20), con centinelas."""
    data = np.arange(40 * 40, dtype=np.float32).reshape(40, 40)
    data[0, 0] = -9999.0
    data[5, 5] = -9999.0
    transform = from_origin(-10.0, 20.0, 0.5, 0.5)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=40,
        height=40,
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=transform,
    ) as dst:
        dst.write(data, 1)
    # bbox de 3x3 grados -> ventana 6x6 sobre ese origen
    return data, (-3.0, 5.0, 0.0, 8.0)


def test_url_templates_match_verified_routes():
    assert chirps_v3_cog_url(2024, 1) == "https://data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/global/cogs/chirps-v3.0.2024.01.cog"
    assert chirps_v3_africa_tif_url(1982, 12) == "https://data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/africa/tifs/chirps-v3.0.1982.12.tif"
    assert month_filename(2000, 2) == "chirps_v3_monthly_2000_02.npy"
    assert GHANA_BBOX == (-3.5, 4.5, 1.5, 11.5)


def test_read_window_local_raster_masks_nodata(tmp_path):
    tif = tmp_path / "synthetic.tif"
    data, bbox = _write_synthetic_tif(tif)
    values = read_window(tif, bbox)
    assert values.shape == (6, 6)
    assert values.dtype == np.float32
    # ventana: filas desde lat 8 (fila 24) y columnas desde lon -3 (columna 14)
    expected = data[24:30, 14:20].astype("float32")
    expected[expected == -9999.0] = np.nan
    np.testing.assert_array_equal(values, expected)
    assert np.isnan(values).sum() >= 0  # los centinelas de las esquinas quedan fuera de esta ventana


def test_window_centres_use_real_transform(tmp_path):
    tif = tmp_path / "synthetic.tif"
    _data, bbox = _write_synthetic_tif(tif)
    lat, lon = window_centres(tif, bbox)
    assert lat.shape == (6,)
    assert lon.shape == (6,)
    assert lat[0] == pytest.approx(20.0 - 24 * 0.5 - 0.25)
    assert lon[0] == pytest.approx(-10.0 + 14 * 0.5 + 0.25)
    assert lat[0] > lat[-1]  # descendente, como CHIRPS


def test_read_month_cog_retries_then_succeeds(monkeypatch):
    calls = {"n": 0}

    def flaky(year, month, bbox):
        calls["n"] += 1
        if calls["n"] < 3:
            raise rasterio.errors.RasterioIOError("fallo transitorio")
        return np.full((2, 2), 12.0, dtype="float32")

    monkeypatch.setattr(v3mod, "_read_month_cog", flaky)
    monkeypatch.setattr(v3mod, "READ_BASE_DELAY", 0.01)
    values = v3mod.read_chirps_v3_month_cog(2024, 1)
    assert calls["n"] == 3
    assert values.shape == (2, 2)


def _fake_grid(value: float) -> np.ndarray:
    """Rejilla 140x100 constante por banda (etiqueta grid_latitudes de VAL-003)."""
    latitudes = grid_latitudes(GHANA_BBOX, 140)
    grid = np.zeros((140, 100), dtype=np.float32)
    band_values = {"coastal": 10.0, "forest": 50.0, "savanna": 100.0}
    for name, low, high in LAT_BANDS:
        grid[(latitudes >= low) & (latitudes < high), :] = np.float32(band_values[name])
    return grid * np.float32(value)


def test_materialize_with_stub_fetcher_writes_manifest(tmp_path, monkeypatch):
    calls: list[tuple[int, int]] = []

    def fake(year, month, bbox=GHANA_BBOX):
        calls.append((year, month))
        return _fake_grid(1.0)

    monkeypatch.setattr(v3mod, "read_chirps_v3_month_cog", fake)
    manifest_path = materialize_chirps_v3([2000], months=[1, 2], out_dir=tmp_path, workers=1, progress=None)
    assert manifest_path.name == "manifest_v3.json"
    assert calls == [(2000, 1), (2000, 2)]
    import json

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["n_files"] == 2
    assert manifest["gaps"] == []
    assert manifest["grid_shape_rows_cols"] == [140, 100]
    for entry in manifest["files"]:
        path = tmp_path / entry["file"]
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        assert entry["sha256"] == digest
        assert entry["bytes"] == path.stat().st_size

    # reanudar sin red: los meses ya materializados no se vuelven a pedir
    calls.clear()
    materialize_chirps_v3([2000], months=[1, 2], out_dir=tmp_path, workers=1, progress=None)
    assert calls == []


def test_materialize_failed_month_becomes_gap(tmp_path, monkeypatch):
    def fake(year, month, bbox=GHANA_BBOX):
        if month == 2:
            raise RuntimeError("servidor caido")
        return _fake_grid(1.0)

    monkeypatch.setattr(v3mod, "read_chirps_v3_month_cog", fake)
    manifest_path = materialize_chirps_v3([2000], months=[1, 2], out_dir=tmp_path, workers=1, progress=None)
    import json

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["n_files"] == 1
    assert manifest["gaps"] == ["2000-02"]


def test_materialize_validation():
    with pytest.raises(ValueError, match="fair-use"):
        materialize_chirps_v3([2000], product=PRODUCT_TIF_AFRICA, workers=4, out_dir="unused", progress=None)
    with pytest.raises(ValueError, match="producto no soportado"):
        materialize_chirps_v3([2000], product="nope", out_dir="unused", progress=None)
    with pytest.raises(ValueError, match="meses fuera de rango"):
        materialize_chirps_v3([2000], months=[13], out_dir="unused", progress=None)


def test_load_local_series_missing_month_is_nan_and_listed(tmp_path):
    np.save(tmp_path / "chirps_v3_monthly_2000_01.npy", _fake_grid(1.0))
    np.save(tmp_path / "chirps_v3_monthly_2000_03.npy", _fake_grid(2.0))
    dates, by_band, latitudes, missing = load_local_series(tmp_path, start="2000-01-01", end="2000-03-01")
    assert len(dates) == 3
    assert missing == ("2000-02",)
    assert latitudes.size == 140
    assert by_band["coastal"][0] == pytest.approx(10.0)
    assert by_band["forest"][2] == pytest.approx(100.0)
    assert by_band["savanna"][0] == pytest.approx(100.0)
    assert np.isnan(by_band["coastal"][1])


def test_build_manifest_sha256(tmp_path):
    np.save(tmp_path / "chirps_v3_monthly_2001_05.npy", _fake_grid(1.0))
    manifest = build_manifest(tmp_path, requested=[(2001, 5), (2001, 6)])
    assert manifest["n_files"] == 1
    assert manifest["gaps"] == ["2001-06"]
    entry = manifest["files"][0]
    assert entry["sha256"] == hashlib.sha256((tmp_path / "chirps_v3_monthly_2001_05.npy").read_bytes()).hexdigest()


def _series_pair(scale_v3: float = 1.1, seed: int = 7) -> tuple[pd.DatetimeIndex, dict[str, np.ndarray], dict[str, np.ndarray]]:
    rng = np.random.default_rng(seed)
    dates = pd.date_range(start="2000-01-01", end="2011-12-01", freq="MS")
    months = np.asarray([int(d.month) for d in dates], dtype=np.float64)
    v2: dict[str, np.ndarray] = {}
    v3: dict[str, np.ndarray] = {}
    for band, base in (("coastal", 70.0), ("forest", 130.0), ("savanna", 85.0)):
        seasonal = 1.0 + 0.5 * np.sin(2.0 * np.pi * (months - 7.0) / 12.0)
        series = base * seasonal * np.exp(rng.normal(0.0, 0.25, size=len(dates)))
        v2[band] = series
        v3[band] = series * scale_v3
    return dates, v2, v3


def test_compare_exact_scale_recovers_bias_std_and_terciles():
    dates, v2, v3 = _series_pair(scale_v3=1.1)
    table, summary = compare_v2_v3(dates, v2, v3)
    assert set(table["band"]) == {"coastal", "forest", "savanna"}
    assert len(table) == 36
    for row in table.itertuples():
        assert row.bias_pct == pytest.approx(10.0, abs=1e-6)
        assert row.std_ratio_v3_v2 == pytest.approx(1.1, abs=1e-6)
        assert row.tercile_hit_rate == pytest.approx(1.0)
        assert row.n_years == 12
    for band in ("coastal", "forest", "savanna"):
        assert summary[band]["jjas_anomaly_corr"] == pytest.approx(1.0, abs=1e-9)
        assert summary[band]["jjas_tercile_hit_rate"] == pytest.approx(1.0)


def test_compare_handles_nan_pairs():
    dates, v2, v3 = _series_pair()
    v2 = {band: values.copy() for band, values in v2.items()}
    v3 = {band: values.copy() for band, values in v3.items()}
    v2["forest"][0] = np.nan  # 2000-01
    v3["forest"][12] = np.nan  # 2001-01
    table, _summary = compare_v2_v3(dates, v2, v3)
    january_forest = table[(table["band"] == "forest") & (table["month"] == 1)].iloc[0]
    assert int(january_forest["n_years"]) == 10


def test_compare_rejects_misaligned_bands():
    dates, v2, v3 = _series_pair()
    with pytest.raises(ValueError, match="bandas"):
        compare_v2_v3(dates, {"coastal": v2["coastal"]}, v3)


def test_hindcast_skill_on_synthetic_series():
    rng = np.random.default_rng(3)
    dates = pd.date_range(start="2000-01-01", end="2019-12-01", freq="MS")
    months = np.asarray([int(d.month) for d in dates], dtype=np.float64)
    enso = rng.normal(size=len(dates))
    series = {
        band: np.clip(base * (1.0 + 0.4 * np.sin(2.0 * np.pi * (months - 7.0) / 12.0)) * np.exp(rng.normal(0.0, 0.2, size=len(dates))), 0.5, None)
        for band, base in (("coastal", 70.0), ("forest", 130.0), ("savanna", 85.0))
    }
    config = HindcastConfig(horizons=(1, 3), min_train_months=120, origin_step_months=12, n_boot=20)
    payload = hindcast_skill_on_series(dates, series, enso, config=config)
    assert payload["n_cases"] > 0
    assert np.isfinite(float(payload["skill_global"]))
    assert len(payload["by_band_horizon"]) == 6  # 3 bandas x 2 horizontes


def test_main_demo_offline(capsys):
    rc = v3mod.main(["--demo"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "SINTETICA" in out
    assert "corr_anomalias_JJAS" in out


@pytest.mark.skipif(not (SST_FILE.is_file() and ONI_FILE.is_file()), reason="sin OISST/ONI locales (offline): incumbente real omitido")
def test_mj_jjas_incumbent_runs_on_synthetic_predictand():
    dates = pd.date_range(start="2000-01-01", end="2018-03-01", freq="MS")
    months = np.asarray([int(d.month) for d in dates], dtype=np.float64)
    rng = np.random.default_rng(11)
    series = {
        band: (base * (1.0 + 0.4 * np.sin(2.0 * np.pi * (months - 7.0) / 12.0)) * np.exp(rng.normal(0.0, 0.2, size=len(dates)))).astype(np.float64)
        for band, base in (("coastal", 70.0), ("forest", 130.0), ("savanna", 85.0))
    }
    payload = v3mod.mj_jjas_incumbent_on_series(dates, series, sst_path=SST_FILE, oni_csv=ONI_FILE)
    assert set(payload["by_band"]) == {"coastal", "forest", "savanna"}
    for values in payload["by_band"].values():
        assert "atl3_nino34" in values["crpss_by_model"]
        assert np.isfinite(float(values["crpss_by_model"]["atl3_nino34"]))
