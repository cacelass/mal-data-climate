"""Tests de CLIMATE-019: gradiente atlántico invernal (Bello & Li 2025).

Offline: todo sintético etiquetado; los tests con datos reales locales se
saltan si faltan los ficheros en ``data/raw/``.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from mal_data_climate.ml.atlantic_gradient import (
    CANDIDATE_MODELS,
    GATE_MIN_DELTA_CRPSS,
    MODEL_NAMES,
    NORTH_BOX,
    PROXY_LABEL,
    REFERENCE_MODEL,
    SOUTH_BOX,
    BoxMonthlySeries,
    design_row,
    evaluate_observed_walk_forward,
    expanding_anomalies,
    gate_verdict_for_model,
    gate_verdicts,
    gradient_series,
    load_sst_provenance,
    main,
    make_box_monthly_series,
    make_synthetic_gradient_fixture,
    oni_decomposition,
    predictors_for_split,
    seasonal_mean_by_year,
)

ROOT = Path(__file__).resolve().parents[1]
SST_FILE = ROOT / "data" / "raw" / "sst" / "oisst_v21_monthly_atlantic_40W20E_10S10N_1982-2020.nc"
PROVENANCE_FILE = ROOT / "data" / "raw" / "sst" / "oisst_provenance.json"


def _dates(years: list[int]) -> pd.DatetimeIndex:
    return pd.date_range(start=f"{years[0]}-01-01", periods=12 * len(years), freq="MS")


# --- Cajas y etiqueta del proxy truncado ------------------------------------


def test_boxes_and_truncated_proxy_label() -> None:
    assert (NORTH_BOX.lat_min, NORTH_BOX.lat_max) == (5.0, 10.0)
    assert (SOUTH_BOX.lat_min, SOUTH_BOX.lat_max) == (-10.0, -5.0)
    assert (NORTH_BOX.lon_min, NORTH_BOX.lon_max) == (-40.0, -15.0)
    assert (SOUTH_BOX.lon_min, SOUTH_BOX.lon_max) == (-40.0, -15.0)
    # Etiquetado obligatorio: proxy truncado, NO el AMM/SSTID canónico.
    assert "proxy truncado" in PROXY_LABEL.lower()
    assert "no amm/sstid canónico" in PROXY_LABEL.lower()
    assert REFERENCE_MODEL == "atl3_oni"
    assert MODEL_NAMES == (
        "atl3_oni",
        "atl3_oni_g_djf",
        "atl3_oni_g_mam",
        "atl3_oni_posneg",
        "atl3_oni_interaction",
    )
    assert set(CANDIDATE_MODELS) == set(MODEL_NAMES) - {REFERENCE_MODEL}
    assert GATE_MIN_DELTA_CRPSS == 0.02


# --- Agregación estacional por año objetivo ----------------------------------


def test_djf_season_belongs_to_january_year() -> None:
    dates = _dates([2000, 2001])
    values = np.arange(len(dates), dtype=float)
    djf = seasonal_mean_by_year(dates, values, season="DJF")
    # DJF 2001 = media(Dec-2000, Jan-2001, Feb-2001) = media(11, 12, 13).
    assert djf[2001] == pytest.approx(12.0)
    # DJF 2000 necesitaría Dec-1999 (ausente): año incompleto, se omite.
    assert 2000 not in djf
    mj = seasonal_mean_by_year(dates, values, season="MJ")
    assert mj[2000] == pytest.approx((4.0 + 5.0) / 2.0)


def test_seasonal_mean_skips_incomplete_and_nonfinite() -> None:
    dates = _dates([2000, 2001])
    values = np.ones(len(dates))
    values[16] = np.nan  # May-2001
    mj = seasonal_mean_by_year(dates, values, season="MJ")
    assert 2000 in mj
    assert 2001 not in mj
    with pytest.raises(ValueError):
        seasonal_mean_by_year(dates, values, season="XXX")


# --- Gradiente z sin fuga: estadísticas solo de años < test_year ------------


def test_gradient_z_manual_and_future_perturbation() -> None:
    north = {2000: 10.0, 2001: 12.0, 2002: 14.0, 2003: 16.0, 2004: 999.0}
    south = {2000: 26.0, 2001: 24.0, 2002: 22.0, 2003: 20.0, 2004: -999.0}
    grad = gradient_series(north, south, test_year=2004)
    # Train 2000-2003: N media=13 desv=sqrt(5); S media=23 desv=sqrt(5).
    # G(2003) = (16-13)/sqrt(5) - (20-23)/sqrt(5) = 6/sqrt(5).
    assert grad[2003] == pytest.approx(6.0 / np.sqrt(5.0))
    # Perturbar el futuro (2004) no cambia G(2003) ni las estadísticas de train.
    north2 = dict(north)
    south2 = dict(south)
    north2[2004] = -999.0
    south2[2004] = 999.0
    grad2 = gradient_series(north2, south2, test_year=2004)
    assert grad2[2003] == pytest.approx(grad[2003])


def test_gradient_zero_variance_train_raises() -> None:
    with pytest.raises(ValueError):
        gradient_series({2000: 1.0, 2001: 1.0, 2002: 5.0}, {2000: 1.0, 2001: 2.0, 2002: 5.0}, test_year=2002)


# --- Climatología expansiva de la serie de caja ------------------------------


def test_expanding_anomalies_never_use_target_year_onwards() -> None:
    years = np.repeat([2000, 2001, 2002], 12)
    months = np.tile(np.arange(1, 13), 3)
    series = np.arange(36, dtype=float)
    anom = expanding_anomalies(series, months, years, test_year=2002)
    # Climatología de 2002 solo con 2000-2001: mes m -> media(serie[m-1], serie[12+m-1]).
    expected_jan_2002 = 24.0 - (0.0 + 12.0) / 2.0
    assert anom[24] == pytest.approx(expected_jan_2002)
    perturbed = series.copy()
    perturbed[24:] += 1000.0  # futuro >= 2002: no toca la climatología de 2002
    anom2 = expanding_anomalies(perturbed, months, years, test_year=2002)
    # La climatología 2002 no cambió: la anomalía futura sube exactamente lo perturbado.
    assert np.allclose(anom2[24:], anom[24:] + 1000.0)
    # Y la anomalía de años < 2002 es idéntica tras perturbar >=2002.
    assert np.allclose(anom2[:24], anom[:24])


# --- Diseño de modelos y descomposición ONI ----------------------------------


def test_oni_decomposition_and_design_rows() -> None:
    assert oni_decomposition(1.5) == (1.5, 0.0)
    assert oni_decomposition(-2.0) == (0.0, -2.0)
    assert oni_decomposition(0.0) == (0.0, 0.0)

    from mal_data_climate.ml.atlantic_gradient import PredictorRow

    row = PredictorRow(atl3_mj=2.0, oni_mj=-1.0, g_djf=3.0, g_mam=4.0)
    assert row.oni_pos == 0.0
    assert row.oni_neg == -1.0
    assert row.oni_x_atl3 == -2.0
    assert design_row(row, "atl3_oni").tolist() == [2.0, -1.0]
    assert design_row(row, "atl3_oni_g_djf").tolist() == [2.0, -1.0, 3.0]
    assert design_row(row, "atl3_oni_g_mam").tolist() == [2.0, -1.0, 4.0]
    assert design_row(row, "atl3_oni_posneg").tolist() == [2.0, 0.0, -1.0]
    assert design_row(row, "atl3_oni_interaction").tolist() == [2.0, -1.0, -2.0]
    with pytest.raises(ValueError):
        design_row(row, "modelo_inventado")


# --- Gate pre-registrado ------------------------------------------------------


def test_gate_boundaries() -> None:
    ok = gate_verdict_for_model("atl3_oni_g_djf", {"coastal": 0.02, "forest": 0.03, "savanna": -0.02})
    assert ok.adopted is True  # umbrales inclusivos: 0.02 y -0.02 exactos pasan
    low_coastal = gate_verdict_for_model("atl3_oni_g_mam", {"coastal": 0.019, "forest": 0.03, "savanna": 0.0})
    assert low_coastal.adopted is False
    assert "coastal" in low_coastal.reason
    bad_savanna = gate_verdict_for_model("atl3_oni_posneg", {"coastal": 0.05, "forest": 0.05, "savanna": -0.021})
    assert bad_savanna.adopted is False
    assert "savanna" in bad_savanna.reason
    with pytest.raises(ValueError):
        gate_verdict_for_model("atl3_oni", {"coastal": 0.0, "forest": 0.0, "savanna": 0.0})
    with pytest.raises(ValueError):
        gate_verdict_for_model("atl3_oni_g_djf", {"coastal": 0.0, "forest": 0.0})


# --- Walk-forward completo sobre fixture sintética etiquetada ----------------


def test_walk_forward_synthetic_models_and_gate() -> None:
    fx = make_synthetic_gradient_fixture(n_years=40, seed=7)
    results = evaluate_observed_walk_forward(
        fx.sst,
        fx.latitudes,
        fx.longitudes,
        fx.months,
        fx.years,
        fx.oni_monthly,
        fx.precip_by_band,
        fx.precip_months,
        fx.precip_years,
        min_train_years=12,
        test_start_year=2001,
        test_end_year=2020,
    )
    assert set(results) == {"coastal", "forest", "savanna"}
    for band, res in results.items():
        assert res.test_years[0] == 2001, band
        assert res.test_years[-1] == 2020, band
        assert res.test_years.size == 20, band
        assert tuple(res.crpss_by_model) == MODEL_NAMES
        assert res.delta_crpps_vs_incumbent[REFERENCE_MODEL] == pytest.approx(0.0)
        for model in MODEL_NAMES:
            assert np.isfinite(res.crpss_by_model[model]), (band, model)
            assert np.isfinite(res.delta_crpps_vs_incumbent[model]), (band, model)
    verdicts = gate_verdicts(results)
    assert set(verdicts) == set(CANDIDATE_MODELS)
    for verdict in verdicts.values():
        assert isinstance(verdict.adopted, bool)
        assert verdict.reason


def test_walk_forward_rejects_min_train_below_12_and_bad_range() -> None:
    fx = make_synthetic_gradient_fixture(n_years=40, seed=7)
    with pytest.raises(ValueError):
        evaluate_observed_walk_forward(
            fx.sst, fx.latitudes, fx.longitudes, fx.months, fx.years, fx.oni_monthly,
            fx.precip_by_band, fx.precip_months, fx.precip_years, min_train_years=8,
        )
    with pytest.raises(ValueError):
        evaluate_observed_walk_forward(
            fx.sst, fx.latitudes, fx.longitudes, fx.months, fx.years, fx.oni_monthly,
            fx.precip_by_band, fx.precip_months, fx.precip_years,
            test_start_year=2021, test_end_year=2020,
        )


def test_predictors_for_split_future_sst_perturbation_no_leakage() -> None:
    # Perturbar la SST de años > Y no cambia ningún predictor de años <= Y
    # en el split Y (climatología y z solo con años < Y).
    fx = make_synthetic_gradient_fixture(n_years=40, seed=11)
    base = make_box_monthly_series(fx.sst, fx.latitudes, fx.longitudes, fx.months, fx.years)
    rows_base = predictors_for_split(base, fx.oni_monthly, test_year=2010)
    sst2 = fx.sst.copy()
    future = fx.years > 2010
    sst2[future] += 8.0
    perturbed = make_box_monthly_series(sst2, fx.latitudes, fx.longitudes, fx.months, fx.years)
    rows2 = predictors_for_split(perturbed, fx.oni_monthly, test_year=2010)
    for year in rows_base:
        if year <= 2010:
            assert rows2[year].atl3_mj == pytest.approx(rows_base[year].atl3_mj)
            assert rows2[year].g_djf == pytest.approx(rows_base[year].g_djf)
            assert rows2[year].g_mam == pytest.approx(rows_base[year].g_mam)
            assert rows2[year].oni_mj == pytest.approx(rows_base[year].oni_mj)


def test_predictors_for_split_requires_history() -> None:
    fx = make_synthetic_gradient_fixture(n_years=40, seed=3)
    box = make_box_monthly_series(fx.sst, fx.latitudes, fx.longitudes, fx.months, fx.years)
    assert isinstance(box, BoxMonthlySeries)
    with pytest.raises(ValueError):
        predictors_for_split(box, fx.oni_monthly, test_year=int(fx.years.min()))


# --- CLI ----------------------------------------------------------------------


def test_main_demo_runs_and_is_labelled_synthetic(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--demo"]) == 0
    out = capsys.readouterr().out
    assert "SINTETICA" in out
    assert "proxy truncado" in out.lower()


def test_main_real_and_demo_conflict() -> None:
    assert main(["--real", "--demo"]) == 2


# --- Datos reales locales (skip si faltan) ------------------------------------


@pytest.mark.skipif(not SST_FILE.is_file(), reason="SST OISST local ausente en data/raw/sst/")
def test_real_sst_provenance_and_box_series() -> None:
    from mal_data_climate.ml.atlantic_gradient import default_sst_path
    from mal_data_climate.ml.eani_cani import load_oistt_monthly

    # El defecto es el subset más reciente (1982-2024 si está descargado;
    # 1982-2020 en instalaciones con solo el antiguo).
    newest = default_sst_path(ROOT)
    assert newest.is_file()
    assert newest.parent == SST_FILE.parent
    prov = load_sst_provenance(newest)
    assert prov.get("file") == newest.name
    subset = prov.get("subset")
    assert isinstance(subset, dict)
    assert subset.get("lat_south") == -10 and subset.get("lat_north") == 10

    data = load_oistt_monthly(newest)
    assert int(data.years.min()) == 1982
    assert int(data.years.max()) >= 2020
    box = make_box_monthly_series(data.sst, data.latitudes, data.longitudes, data.months, data.years)
    assert np.all(np.isfinite(box.north))
    assert np.all(np.isfinite(box.south))
    oni = np.zeros(box.years.size)
    rows = predictors_for_split(box, oni, test_year=2020)
    assert 2020 in rows
    assert np.isfinite(rows[2020].g_djf)
    assert np.isfinite(rows[2020].g_mam)
    assert np.isfinite(rows[2020].atl3_mj)


def test_default_sst_path_prefers_latest_subset(tmp_path: Path) -> None:
    sst_dir = tmp_path / "data" / "raw" / "sst"
    sst_dir.mkdir(parents=True)
    old = sst_dir / "oisst_v21_monthly_atlantic_40W20E_10S10N_1982-2020.nc"
    new = sst_dir / "oisst_v21_monthly_atlantic_40W20E_10S10N_1982-2024.nc"
    old.write_bytes(b"old")
    new.write_bytes(b"new")
    from mal_data_climate.ml.atlantic_gradient import default_sst_path

    assert default_sst_path(tmp_path) == new
    new.unlink()
    assert default_sst_path(tmp_path) == old  # compatibilidad con el fichero antiguo


def test_load_sst_provenance_prefers_per_file_sidecar(tmp_path: Path) -> None:
    old = tmp_path / "oisst_v21_monthly_atlantic_40W20E_10S10N_1982-2020.nc"
    new = tmp_path / "oisst_v21_monthly_atlantic_40W20E_10S10N_1982-2024.nc"
    old.write_bytes(b"")
    new.write_bytes(b"")
    (tmp_path / "oisst_provenance.json").write_text(json.dumps({"file": old.name, "sha256": "old"}), encoding="utf-8")
    (tmp_path / (new.stem + ".provenance.json")).write_text(json.dumps({"file": new.name, "sha256": "new"}), encoding="utf-8")
    assert load_sst_provenance(old)["sha256"] == "old"
    assert load_sst_provenance(new)["sha256"] == "new"
