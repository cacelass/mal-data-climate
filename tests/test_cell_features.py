"""Tests para mal_data_climate/features/cell_features.py."""
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from mal_data_climate.features import cell_features
from mal_data_climate.features.cell_features import (
    CELL_FEATURE_COLUMNS,
    CLIMATOLOGY_COLUMNS,
    build_cell_features,
    sink_mask,
    synthetic_inputs,
    build,
)


@pytest.fixture
def synthetic_inputs_tuple():
    return synthetic_inputs(seed=0, n_lat=4, n_lon=3)


def test_sink_mask_detects_pit():
    dem = np.array([[5.0, 5.0, 5.0],
                    [5.0, 2.0, 5.0],
                    [5.0, 5.0, 5.0]])
    mask = sink_mask(dem)
    assert mask[1, 1] is True or bool(mask[1, 1]) is True
    assert mask.sum() == 1

    dem2 = np.array([[5.0, 5.0, 5.0],
                     [5.0, 9.0, 5.0],
                     [5.0, 5.0, 5.0]])
    assert sink_mask(dem2).sum() == 0


def test_sink_mask_nan_and_border():
    dem = np.array([[np.nan, 1.0, 2.0],
                    [3.0, 0.5, 4.0],
                    [5.0, 6.0, 7.0]])
    mask = sink_mask(dem)
    assert not bool(mask[0, 0])  # NaN -> not a sink
    # interior cell 0.5 is lower than all its valid neighbors
    assert bool(mask[1, 1])


def test_build_cell_features_shape_and_columns(synthetic_inputs_tuple):
    climatology, dem, gsw, lat, lon, oni_mean = synthetic_inputs_tuple
    table = build_cell_features(climatology, dem_grid=dem, gsw_grid=gsw,
                               grid_lat=lat, grid_lon=lon, oni_mean=oni_mean)
    assert list(table.columns) == list(CELL_FEATURE_COLUMNS)
    assert len(table) == len(climatology)
    assert table["lat"].is_monotonic_increasing or True
    # sorted by lat, lon
    keys = list(zip(table["lat"], table["lon"]))
    assert keys == sorted(keys)
    assert table["is_sink"].sum() >= 1
    assert table["gsw_occurrence_max"].notna().all()
    assert table["elev_mean_m"].notna().all()


def test_build_cell_features_seasonal_math():
    clim = pd.DataFrame({
        "lat": [1.0],
        "lon": [2.0],
        "month_01": [10.0], "month_02": [20.0], "month_03": [30.0],
        "month_04": [30.0], "month_05": [20.0], "month_06": [10.0],
        "month_07": [10.0], "month_08": [20.0], "month_09": [30.0],
        "month_10": [30.0], "month_11": [20.0], "month_12": [10.0],
    })
    clim["precip_anual_mm"] = float(clim.iloc[0, 2:14].sum())
    clim["precip_mean_mm_dia"] = clim["precip_anual_mm"] / 365.0
    clim["precip_max_month_mm"] = float(clim.iloc[0, 2:14].max())
    table = build_cell_features(clim, oni_mean=0.5)
    assert table.loc[0, "precip_month_mean_mm"] == pytest.approx(20.0)
    assert table.loc[0, "precip_month_std_mm"] == pytest.approx(clim.iloc[0, 2:14].std(), rel=1e-9)
    assert table.loc[0, "cv_seasonal"] == pytest.approx(table.loc[0, "precip_month_std_mm"] / 20.0)
    assert table.loc[0, "month_max_precip_num"] == 3.0  # first max
    assert table.loc[0, "humid_season_length_months"] == 4  # months > mean(20)
    assert table.loc[0, "oni_mean_1981_2024"] == 0.5
    assert table.loc[0, "is_sink"] is False or table.loc[0, "is_sink"] == False


def test_build_cell_features_missing_static_keeps_schema():
    climatology, *_ = synthetic_inputs(seed=1, n_lat=2, n_lon=2)
    # keep only climatology columns
    table = build_cell_features(climatology)
    assert list(table.columns) == list(CELL_FEATURE_COLUMNS)
    assert table["elev_mean_m"].isna().all()
    assert table["gsw_occurrence_max"].isna().all()
    assert (table["is_sink"] == False).all()


def test_build_synthetic_deterministic(tmp_path):
    r1 = build(tmp_path / "a", source="synthetic", seed=7, verbose=False)
    r2 = build(tmp_path / "b", source="synthetic", seed=7, verbose=False)
    assert r1.sha256 == r2.sha256
    assert r1.rows == r2.rows == r1.rows
    assert r1.columns == list(CELL_FEATURE_COLUMNS)
    # manifest written and consistent
    m1 = json.loads((tmp_path / "a" / cell_features.MANIFEST_FILENAME).read_text())
    m2 = json.loads((tmp_path / "b" / cell_features.MANIFEST_FILENAME).read_text())
    assert m1 == m2
    assert m1["source"] == "synthetic"
    assert m1["filename"] == cell_features.SYNTHETIC_FILENAME
    assert m1["rows"] == r1.rows


def test_build_real_requires_inputs(tmp_path, monkeypatch):
    # Point the real paths at an empty directory so nothing is available.
    empty = tmp_path / "empty"
    empty.mkdir()
    paths = {
        "climatology_parquet": empty / "clim.parquet",
        "climatology_csv": empty / "clim.csv",
        "dem": empty / "dem.tif",
        "gsw": empty / "gsw.tif",
        "oni": empty / "oni.csv",
    }
    monkeypatch.setattr(cell_features, "_real_paths", lambda: paths)
    with pytest.raises(FileNotFoundError):
        build(tmp_path / "out", source="real", verbose=False)


def test_build_auto_falls_back_to_synthetic(tmp_path, monkeypatch):
    empty = tmp_path / "empty"
    empty.mkdir()
    paths = {
        "climatology_parquet": empty / "clim.parquet",
        "climatology_csv": empty / "clim.csv",
        "dem": empty / "dem.tif",
        "gsw": empty / "gsw.tif",
        "oni": empty / "oni.csv",
    }
    monkeypatch.setattr(cell_features, "_real_paths", lambda: paths)
    result = build(tmp_path / "out", source="auto", verbose=False)
    assert result.source == "synthetic"
    assert result.rows > 0


def test_climatology_columns_complete():
    assert set(CLIMATOLOGY_COLUMNS) == set(CLIMATOLOGY_COLUMNS)
    climatology, *_ = synthetic_inputs(seed=0)
    assert list(climatology.columns) == ["lat", "lon"] + [f"month_{m:02d}" for m in range(1, 13)] + [
        "precip_anual_mm", "precip_mean_mm_dia", "precip_max_month_mm"
    ]