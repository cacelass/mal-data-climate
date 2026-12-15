"""Tests HYDRO-001 ronda 2: datos reales (SoilGrids/GSW) — offline.

Las funciones puras (agregación a celdas, conversión de unidades, fracciones
mensuales GSW, meses consecutivos) se prueban con fixtures pequeñas
sintéticas — eso verifica el código, no los datos. Los tests de integración
leen los parquet descargados en ``data/processed/`` y se **saltan** si no
están (CI sin red/datos): nunca descargan nada.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from mal_data_climate.ml.hydrology import (
    gsw_monthly_tile_url,
    longest_wet_run_months,
    monthly_cell_water_fractions,
    penman_monteith_et_mm,
    penman_monteith_series,
    wet_month_runs,
)
from mal_data_climate.ml.soilgrids_loader import (
    SOILGRIDS_DEPTHS_CM,
    SOILGRIDS_PROPERTIES,
    aggregate_pixels_to_cells,
    build_gsw_kumasi_monthly_table,
    build_kumasi_soil_table,
    convert_soilgrids_value,
    decode_texture_fractions,
    kumasi_cells,
    soilgrids_vrt_url,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
SOIL_PARQUET = REPO_ROOT / "data/processed/soilgrids_kumasi.parquet"
GSW_PARQUET = REPO_ROOT / "data/processed/gsw_kumasi_2020_monthly_fractions.parquet"


# --- SoilGrids: URLs, unidades, texturas --------------------------------------


def test_soilgrids_vrt_url_and_validation() -> None:
    assert soilgrids_vrt_url("clay", "0-5cm") == "https://files.isric.org/soilgrids/latest/data/clay/clay_0-5cm_mean.vrt"
    assert soilgrids_vrt_url("bdod", "5-15cm").endswith("bdod_5-15cm_mean.vrt")
    with pytest.raises(ValueError):
        soilgrids_vrt_url("phh2o", "0-5cm")  # fuera de las propiedades del lecho en v1
    with pytest.raises(ValueError):
        soilgrids_vrt_url("clay", "30-60cm")  # fuera de las profundidades descargadas
    with pytest.raises(ValueError):
        soilgrids_vrt_url("clay", "0-5cm", stat="Q0.5")


def test_convert_soilgrids_value_units() -> None:
    # g/kg → fracción; dg/kg → g/kg (soc); cg/cm³ → kg/m³ (bdod).
    assert convert_soilgrids_value("clay", 250.0) == pytest.approx(0.250)
    assert convert_soilgrids_value("sand", 530.0) == pytest.approx(0.530)
    assert convert_soilgrids_value("soc", 451.6) == pytest.approx(45.16)
    assert convert_soilgrids_value("bdod", 139.4) == pytest.approx(1394.0)
    assert np.isnan(convert_soilgrids_value("clay", float("nan")))
    with pytest.raises(ValueError):
        convert_soilgrids_value("cec", 100.0)


def test_decode_texture_fractions_sum_guard() -> None:
    clay, silt, sand = decode_texture_fractions(220.0, 250.0, 530.0)
    assert (clay, silt, sand) == pytest.approx((0.220, 0.250, 0.530))
    assert clay + silt + sand == pytest.approx(1.0)
    with pytest.raises(ValueError):
        decode_texture_fractions(100.0, 100.0, 100.0)  # suma 300 g/kg: imposible


# --- Rejilla de Ghana / agregación ---------------------------------------------


def test_kumasi_cells_align_with_chirps_grid() -> None:
    cells = kumasi_cells()
    assert len(cells) == 63  # 7 filas × 9 columnas de 0,05° dentro del bbox
    assert cells[0].row == 93 and cells[0].col == 33
    assert cells[0].lat_center == pytest.approx(6.825) and cells[0].lon_center == pytest.approx(-1.825)
    assert cells[-1].row == 99 and cells[-1].col == 41
    assert cells[-1].lat_center == pytest.approx(6.525) and cells[-1].lon_center == pytest.approx(-1.425)
    for cell in cells:
        assert 6.5 <= cell.lat_center <= 6.85
        assert -1.85 <= cell.lon_center <= -1.4


def test_aggregate_pixels_to_cells_fixture() -> None:
    cells = kumasi_cells()[:2]
    c0, _c1 = cells
    values = np.array([[100, 200], [300, -32768]], dtype=np.int16)  # -32768 = nodata SoilGrids
    lats = np.full((2, 2), c0.lat_center)
    lons = np.full((2, 2), c0.lon_center)
    means, counts = aggregate_pixels_to_cells(values, lats, lons, cells)
    assert means[0] == pytest.approx(200.0)  # media de los 3 píxeles válidos
    assert counts[0] == 3
    assert np.isnan(means[1]) and counts[1] == 0  # sin píxeles → NaN, no cero
    with pytest.raises(ValueError):
        aggregate_pixels_to_cells(values, lats[:, :1], lons, cells)


def test_build_kumasi_soil_table_fixture() -> None:
    n = len(kumasi_cells())
    raw_gkg = {"clay": 220.0, "silt": 250.0, "sand": 530.0}
    raw: dict[str, list[float]] = {}
    for prop in SOILGRIDS_PROPERTIES:
        for depth in SOILGRIDS_DEPTHS_CM:
            raw[f"{prop}_{depth}"] = [raw_gkg[prop]] * n if prop in raw_gkg else [450.0 if prop == "soc" else 140.0] * n
    table = build_kumasi_soil_table(raw)
    assert table.shape[0] == n
    assert table["clay_frac_0_5cm"].iloc[0] == pytest.approx(0.220)
    assert table["soc_gkg_0_5cm"].iloc[0] == pytest.approx(45.0)
    assert table["som_frac_0_5cm"].iloc[0] == pytest.approx(0.045 * 1.724)
    assert table["ks_mm_day_0_5cm"].iloc[0] > 0
    assert str(table["texture_0_5cm"].iloc[0])  # textura derivada no vacía


# --- GSW: URL, fracciones, meses consecutivos -----------------------------------


def test_gsw_monthly_tile_url_exact() -> None:
    assert gsw_monthly_tile_url(2020, 1) == (
        "https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GSWE/MonthlyHistory/VER4-0/tiles/2020/2020_01/2020_01-0000280000-0000680000.tif"
    )
    assert gsw_monthly_tile_url(2020, 12).endswith("2020_12-0000280000-0000680000.tif")
    with pytest.raises(ValueError):
        gsw_monthly_tile_url(2020, 13)


def test_monthly_cell_water_fractions_fixture() -> None:
    # 1 mes, 4×4 px, celdas de 2 px: agua (2) en 1 y 4 píxeles según celda.
    monthly = np.array([[[2, 1, 2, 2], [1, 1, 2, 2], [1, 1, 1, 1], [1, 1, 1, 1]]], dtype=np.uint8)
    fracs = monthly_cell_water_fractions(monthly, pixels_per_cell=2)
    assert fracs.shape == (1, 2, 2)
    assert fracs[0, 0, 0] == pytest.approx(0.25)
    assert fracs[0, 0, 1] == pytest.approx(1.0)
    assert fracs[0, 1, 0] == pytest.approx(0.0)
    with pytest.raises(ValueError):
        monthly_cell_water_fractions(monthly, pixels_per_cell=3)  # 4 no es múltiplo de 3


def test_wet_month_runs_and_longest() -> None:
    fracs = [0.0, 0.5, 0.5, 0.0, 0.9, 0.9, 0.9, 0.0]
    assert wet_month_runs(fracs, threshold=0.01) == [2, 3]
    assert longest_wet_run_months(fracs, threshold=0.01) == 3
    assert wet_month_runs([0.0] * 12, threshold=0.01) == []
    assert longest_wet_run_months([0.0] * 12, threshold=0.01) == 0
    assert longest_wet_run_months([0.01] * 12, threshold=0.01) == 12  # umbral inclusivo
    with pytest.raises(ValueError):
        wet_month_runs(fracs, threshold=1.5)


def test_build_gsw_kumasi_monthly_table_fixture() -> None:
    fracs = np.zeros((12, 7, 9))
    fracs[5, 0, 0] = 0.5
    table = build_gsw_kumasi_monthly_table(fracs)
    assert table.shape[0] == 63
    assert "frac_m01" in table.columns and "frac_m12" in table.columns
    assert table["frac_m06"].iloc[0] == pytest.approx(0.5)
    with pytest.raises(ValueError):
        build_gsw_kumasi_monthly_table(np.zeros((12, 2, 2)))


# --- Serie Penman-Monteith -------------------------------------------------------


def test_penman_series_matches_scalar_loop() -> None:
    tmean = np.array([25.0, 28.0, 30.0])
    solar = np.array([18.0, 20.0, 22.0])
    rh = np.array([0.7, 0.6, 0.5])
    series = penman_monteith_series(tmean, solar, rh, 2.0)
    expected = np.array([penman_monteith_et_mm(25.0, 18.0, 0.7, 2.0), penman_monteith_et_mm(28.0, 20.0, 0.6, 2.0), penman_monteith_et_mm(30.0, 22.0, 0.5, 2.0)])
    np.testing.assert_allclose(series, expected)
    # HR escalar constante = broadcast.
    scalar_rh = penman_monteith_series(tmean, solar, 0.6, 2.0)
    assert scalar_rh[1] == pytest.approx(series[1])
    with pytest.raises(ValueError):
        penman_monteith_series(tmean, solar[:2])


# --- Integración con datos descargados (skip si faltan) --------------------------


@pytest.mark.skipif(not SOIL_PARQUET.exists(), reason=f"sin datos descargados: {SOIL_PARQUET} (ver docs/references/07-hidrologia-datos.json)")
def test_soilgrids_parquet_downloaded() -> None:
    import pandas as pd

    table = pd.read_parquet(SOIL_PARQUET)
    assert table.shape[0] == 63
    # Una celda sin píxeles de suelo válidos (documentada): (95, 37) en Kumasi.
    nodata_cells = table[table["clay_frac_0_5cm"].isna()]
    assert nodata_cells.shape[0] == 1
    assert int(nodata_cells.iloc[0]["row"]) == 95 and int(nodata_cells.iloc[0]["col"]) == 37
    valid = table.dropna(subset=["clay_frac_0_5cm", "silt_frac_0_5cm", "sand_frac_0_5cm"])
    assert valid.shape[0] == 62
    for depth_suffix in ("0_5cm", "5_15cm"):
        frac_sum = valid[f"clay_frac_{depth_suffix}"] + valid[f"silt_frac_{depth_suffix}"] + valid[f"sand_frac_{depth_suffix}"]
        assert frac_sum.between(0.85, 1.15).all()
    assert valid["clay_frac_0_5cm"].between(0.0, 1.0).all()
    assert valid["ks_mm_day_0_5cm"].gt(0).all()
    assert valid["texture_0_5cm"].notna().all()


@pytest.mark.skipif(not GSW_PARQUET.exists(), reason=f"sin datos descargados: {GSW_PARQUET} (ver docs/references/07-hidrologia-datos.json)")
def test_gsw_monthly_parquet_downloaded() -> None:
    import pandas as pd

    table = pd.read_parquet(GSW_PARQUET)
    assert table.shape[0] == 63
    frac_cols = [f"frac_m{m:02d}" for m in range(1, 13)]
    assert all(col in table.columns for col in frac_cols)
    assert table[frac_cols].apply(lambda s: s.between(0.0, 1.0).all()).all()
