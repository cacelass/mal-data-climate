"""Tests de sabores ENSO EP/CP e interacción con el Atlántico (CLIMATE-020).

Deterministas (semillas fijas) y rápidos: maquinaria sintética etiquetada;
los tests con datos reales se saltan (skip) si faltan SST/CHIRPS/ONI/CPC.
"""

from pathlib import Path

import numpy as np
import pytest

from mal_data_climate.ml.enso_flavors import (
    CPC_ERSST5_URL,
    MODEL_NAMES,
    REFERENCE_MODEL,
    STRATA,
    classify_djf,
    compute_djf_classifications,
    evaluate_flavor_walk_forward,
    load_ersst_nino,
    main,
    parse_ersst_nino_text,
    sha256_file,
    shrink_coefficients,
    stratified_crpps,
)

# --- Parser CPC ERSSTv5 ---------------------------------------------------------
# Columnas reales del fichero: YR MON NINO1+2 VALOR ANOM NINO3 VALOR ANOM
# NINO4 VALOR ANOM NINO3.4 VALOR ANOM. Los valores están plantados distintos
# por columna para cazar un intercambio de columnas (p. ej. leer el VALOR de
# Niño4 en vez de su ANOM daría ~28 en vez de ~-1).

_SAMPLE_TEXT = """ YR   MON  NINO1+2  ANOM   NINO3    ANOM   NINO4    ANOM   NINO3.4  ANOM
2000   1   23.01   -1.55   23.56   -2.10   26.94   -1.38   24.55   -1.99
2000   2   24.32   -1.78   24.89   -1.52   26.67   -1.53   25.06   -1.69
2000  12   21.72   -1.09   24.15   -1.08   27.14   -1.40   25.29   -1.31
2001   1   24.11    2.46   24.79   -0.87   27.21    0.10   25.24   -0.38
"""


def test_parse_ersst_nino_text_reads_anomaly_columns() -> None:
    series = parse_ersst_nino_text(_SAMPLE_TEXT)
    assert series.years.tolist() == [2000, 2000, 2000, 2001]
    assert series.months.tolist() == [1, 2, 12, 1]
    np.testing.assert_allclose(series.nino12_anom, [-1.55, -1.78, -1.09, 2.46])
    np.testing.assert_allclose(series.nino4_anom, [-1.38, -1.53, -1.40, 0.10])
    assert CPC_ERSST5_URL == "https://www.cpc.ncep.noaa.gov/data/indices/ersst5.nino.mth.91-20.ascii"


def test_parse_ersst_nino_text_validation() -> None:
    with pytest.raises(ValueError):
        parse_ersst_nino_text("")  # sin filas
    with pytest.raises(ValueError):
        parse_ersst_nino_text("2000 1 23.01 -1.55\n")  # columnas de menos
    duplicated = _SAMPLE_TEXT + "2000   1   23.01   -1.55   23.56   -2.10   26.94   -1.38   24.55   -1.99\n"
    with pytest.raises(ValueError):
        parse_ersst_nino_text(duplicated)
    bad_month = "2000  13   23.01   -1.55   23.56   -2.10   26.94   -1.38   24.55   -1.99\n"
    with pytest.raises(ValueError):
        parse_ersst_nino_text(bad_month)


def test_load_ersst_nino_missing_file_and_sha256(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_ersst_nino(tmp_path / "nope.ascii")
    target = tmp_path / "synthetic.ascii"
    target.write_text(_SAMPLE_TEXT, encoding="utf-8")
    series = load_ersst_nino(target)
    assert series.years.size == 4
    assert sha256_file(target) == sha256_file(target)
    assert len(sha256_file(target)) == 64


# --- Clasificación DJF -----------------------------------------------------------


def test_classify_djf_thresholds_and_symmetry() -> None:
    # El Niño (ONI ≥ +0.5): gradiente > 0 → EP; ≤ 0 → CP.
    assert classify_djf(0.5, 0.3) == ("el_nino_ep", "EP")
    assert classify_djf(1.2, -0.1) == ("el_nino_cp", "CP")
    assert classify_djf(1.2, 0.0) == ("el_nino_cp", "CP")
    # Simétrica La Niña (ONI ≤ −0.5): sabor EP si el este enfría más (grad < 0).
    assert classify_djf(-0.5, -0.4) == ("la_nina", "EP")
    assert classify_djf(-1.0, 0.4) == ("la_nina", "CP")
    # Neutral: sin sabor.
    assert classify_djf(0.49, 2.0) == ("neutral", None)
    assert classify_djf(-0.49, -2.0) == ("neutral", None)
    with pytest.raises(ValueError):
        classify_djf(float("nan"), 0.0)
    with pytest.raises(ValueError):
        classify_djf(1.0, 0.0, oni_threshold=0.0)
    with pytest.raises(ValueError):
        classify_djf(1.0, 0.0, gradient_threshold=float("inf"))


def _monthly_arrays() -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Ene/2000..feb/2001 + dic/1999 y dic/2000, con gradientes plantados.

    DJF2000 (dic99-ene-feb00): Niño1+2 media 1.0, Niño4 media 0.0 → grad +1.0;
    ONI de enero 2000 = +0.9 → El Niño EP.
    DJF2001 (dic00-ene-feb01): Niño1+2 media 0.2, Niño4 media 1.0 → grad −0.8;
    ONI de enero 2001 = −0.8 → La Niña, sabor EP simétrico (grad < 0).
    """
    years = np.array([1999, 2000, 2000, 2000, 2000, 2001, 2001])
    months = np.array([12, 1, 2, 3, 12, 1, 2])
    nino12 = np.array([1.0, 1.0, 1.0, 0.0, 0.2, 0.2, 0.2])
    nino4 = np.array([0.0, 0.0, 0.0, 0.0, 1.0, 1.0, 1.0])
    oni = np.array([0.0, 0.9, 0.0, 0.0, 0.0, -0.8, 0.0])
    return years, months, nino12, nino4, oni


def test_compute_djf_classifications_from_monthly_arrays() -> None:
    years, months, nino12, nino4, oni = _monthly_arrays()
    result = compute_djf_classifications([2000, 2001], years=years, months=months, nino12_anom=nino12, nino4_anom=nino4, oni_monthly=oni)
    assert [c.target_year for c in result] == [2000, 2001]
    assert result[0].stratum == "el_nino_ep" and result[0].flavor == "EP"
    assert result[0].oni_djf == pytest.approx(0.9)
    assert result[0].gradient_djf == pytest.approx(1.0)
    assert result[0].nino12_djf == pytest.approx(1.0)
    assert result[0].nino4_djf == pytest.approx(0.0)
    assert result[1].stratum == "la_nina" and result[1].flavor == "EP"
    assert result[1].gradient_djf == pytest.approx(-0.8)
    # Falta febrero de 2001 → error, no silencio.
    keep = ~((years == 2001) & (months == 2))
    with pytest.raises(ValueError):
        compute_djf_classifications([2001], years=years[keep], months=months[keep], nino12_anom=nino12[keep], nino4_anom=nino4[keep], oni_monthly=oni[keep])
    with pytest.raises(ValueError):
        compute_djf_classifications([2000], years=years, months=months, nino12_anom=nino12[:-1], nino4_anom=nino4, oni_monthly=oni)


# --- Shrinkage (pooling parcial) --------------------------------------------------


def test_shrink_coefficients_partial_pooling() -> None:
    pooled = np.array([100.0, 5.0, -10.0])
    flavor = np.array([120.0, 5.0, -40.0])
    # n=0 → pooled puro; n=K → punto medio; n≫K → casi el de sabor.
    np.testing.assert_allclose(shrink_coefficients(pooled, flavor, 0, shrink_k=5.0), pooled)
    np.testing.assert_allclose(shrink_coefficients(pooled, flavor, 5, shrink_k=5.0), 0.5 * (pooled + flavor))
    shrunk_big = shrink_coefficients(pooled, flavor, 95, shrink_k=5.0)
    assert shrunk_big[2] == pytest.approx(-10.0 + (95.0 / 100.0) * -30.0)
    with pytest.raises(ValueError):
        shrink_coefficients(pooled, flavor[:-1], 5)
    with pytest.raises(ValueError):
        shrink_coefficients(pooled, flavor, 5, shrink_k=0.0)
    with pytest.raises(ValueError):
        shrink_coefficients(pooled, flavor, -1)


# --- Walk-forward sintético con sabores plantados ---------------------------------


def _planted_flavor_data(seed: int = 7, n_years: int = 60) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, tuple[str, ...]]:
    """Lluvia construida: la pendiente ONI depende del sabor (EP −40, CP −5).

    Estratos en ciclo EP/CP/La Niña/Neutral para que entrenamiento y test
    tengan eventos de cada sabor; ATL3 suma 8 mm/°C y CANI no hace nada.
    """
    rng = np.random.default_rng(seed)
    years = 2000 + np.arange(n_years)
    cycle = ("el_nino_ep", "el_nino_cp", "la_nina", "neutral")
    strata = tuple(cycle[i % 4] for i in range(n_years))
    atl3 = rng.normal(0.0, 1.0, n_years)
    cani = rng.normal(0.0, 1.0, n_years)
    oni = rng.normal(0.0, 1.0, n_years)
    slope = np.array([{"el_nino_ep": -40.0, "el_nino_cp": -5.0, "la_nina": 10.0, "neutral": 0.0}[s] for s in strata])
    target = 150.0 + 8.0 * atl3 + slope * oni + rng.normal(0.0, 12.0, n_years)
    return years, target, atl3, cani, oni, strata


def test_flavor_walk_forward_recovers_planted_flavors() -> None:
    years, target, atl3, cani, oni, strata = _planted_flavor_data()
    result = evaluate_flavor_walk_forward(years, target, atl3, cani, oni, strata, min_train_years=20)
    assert result.model_names == MODEL_NAMES
    assert result.reference_model == REFERENCE_MODEL == "atl3_oni"
    assert result.test_years.tolist() == years[20:].tolist()
    # Con la señal plantada, separar EP/CP (con shrinkage) bate al agrupado.
    assert result.crpss_by_model["ep_cp_shrunk"] > result.crpss_by_model["atl3_oni"]
    assert result.delta_crpps_vs_reference["ep_cp_shrunk"] > 0.02
    assert result.delta_crpps_vs_reference["atl3_oni"] == pytest.approx(0.0)
    # El modelo de sabor solo se aplica en años EP/CP de test (con n_train ≥ 3).
    applied_years = result.test_years[result.ep_cp_applied_by_year]
    strata_by_year = dict(zip(years.tolist(), strata, strict=True))
    assert applied_years.size >= 3
    assert all(strata_by_year[int(y)] in ("el_nino_ep", "el_nino_cp") for y in applied_years.tolist())
    # Estratificado: claves completas, conteos que suman el test, EP estimable aquí.
    assert set(result.crpss_by_stratum) == set(STRATA)
    assert sum(result.n_by_stratum.values()) == result.test_years.size
    assert result.n_by_stratum["el_nino_ep"] >= 3
    assert result.crpss_by_stratum["el_nino_ep"]["ep_cp_shrunk"] is not None
    for crps_values in result.crps_by_model.values():
        assert np.all(np.isfinite(crps_values))


def test_flavor_walk_forward_ep_without_train_events_stays_pooled() -> None:
    # Sin ningún EP en entrenamiento, el coeficiente EP es el agrupado (w=0):
    # el mu de ep_cp en un año EP de test coincide con el del incumbente.
    years, target, atl3, cani, oni, strata = _planted_flavor_data(n_years=40)
    strata = tuple("el_nino_cp" if s == "el_nino_ep" else s for s in strata)
    # Recolocar un único EP al final (solo test): n_train_EP = 0 en su split.
    strata_list = list(strata)
    strata_list[-1] = "el_nino_ep"
    result = evaluate_flavor_walk_forward(years, target, atl3, cani, oni, tuple(strata_list), min_train_years=20)
    assert result.test_strata[-1] == "el_nino_ep"
    assert not bool(result.ep_cp_applied_by_year[-1])
    assert result.mu_by_model["ep_cp_shrunk"][-1] == pytest.approx(result.mu_by_model["atl3_oni"][-1])


def test_flavor_walk_forward_is_causal() -> None:
    years, target, atl3, cani, oni, strata = _planted_flavor_data()
    base = evaluate_flavor_walk_forward(years, target, atl3, cani, oni, strata, min_train_years=20)
    tampered = target.copy()
    tampered[-1] += 500.0
    after = evaluate_flavor_walk_forward(years, tampered, atl3, cani, oni, tuple(strata), min_train_years=20)
    for model in MODEL_NAMES:
        np.testing.assert_allclose(base.mu_by_model[model][:-1], after.mu_by_model[model][:-1])


def test_flavor_walk_forward_validation() -> None:
    years, target, atl3, cani, oni, strata = _planted_flavor_data(n_years=30)
    with pytest.raises(ValueError):
        evaluate_flavor_walk_forward(years, target, atl3, cani, oni, tuple("bad" for _ in strata))
    with pytest.raises(ValueError):
        evaluate_flavor_walk_forward(years[::-1].copy(), target, atl3, cani, oni, strata)
    with pytest.raises(ValueError):
        evaluate_flavor_walk_forward(years, target, atl3, cani, oni, strata, min_train_years=4)
    bad = atl3.copy()
    bad[2] = np.nan
    with pytest.raises(ValueError):
        evaluate_flavor_walk_forward(years, target, bad, cani, oni, strata)


def test_stratified_crpps_declares_small_strata_without_estimating() -> None:
    strata = ("el_nino_ep", "el_nino_ep", "la_nina", "la_nina", "la_nina", "neutral")
    crps_model = {"m": np.array([1.0, 1.0, 5.0, 5.0, 5.0, 9.0])}
    crps_clim = np.array([2.0, 2.0, 10.0, 10.0, 10.0, 10.0])
    table, counts = stratified_crpps(strata, crps_model, crps_clim, min_years=3)
    assert counts == {"el_nino_ep": 2, "el_nino_cp": 0, "la_nina": 3, "neutral": 1}
    assert table["el_nino_ep"]["m"] is None  # n=2 < 3: sin estimar
    assert table["el_nino_cp"]["m"] is None
    assert table["neutral"]["m"] is None
    assert table["la_nina"]["m"] == pytest.approx(0.5)  # 1 − 5/10


def test_demo_main_runs(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--demo"]) == 0
    out = capsys.readouterr().out
    assert "SINTETICA" in out
    assert "ep_cp_shrunk" in out
    assert main([]) == 0
    assert main(["--demo", "--real"]) == 2


# --- Datos reales: skip offline si falta algún fichero ----------------------------

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SST_PATH = _REPO_ROOT / "data" / "raw" / "sst" / "oisst_v21_monthly_atlantic_40W20E_10S10N_1982-2020.nc"
_CHIRPS_CACHE = _REPO_ROOT / "data" / "raw" / "chirps" / ".cache"
_ONI_PATH = _REPO_ROOT / "data" / "raw" / "enso" / "oni.csv"
_CPC_PATH = _REPO_ROOT / "data" / "raw" / "enso" / "ersst5.nino.mth.91-20.ascii"
requires_real = pytest.mark.skipif(
    not (_SST_PATH.is_file() and _CHIRPS_CACHE.is_dir() and _ONI_PATH.is_file() and _CPC_PATH.is_file()),
    reason="SST OISST, caché CHIRPS, ONI o CPC ERSSTv5 ausentes: la maquinaria offline no depende de ellos",
)


@requires_real
def test_real_cpc_series_and_known_djf_events() -> None:
    series = load_ersst_nino(_CPC_PATH)
    assert int(series.years.min()) == 1950
    assert int(series.years.max()) >= 2024
    assert np.all(np.isfinite(series.nino12_anom))
    assert np.all(np.isfinite(series.nino4_anom))

    import pandas as pd

    oni_frame = pd.read_csv(_ONI_PATH)
    oni_lookup = {(int(y), int(m)): float(v) for y, m, v in zip(oni_frame["year"], oni_frame["month"], oni_frame["oni"], strict=True) if np.isfinite(float(v))}
    oni_monthly = np.array([oni_lookup[(int(y), int(m))] for y, m in zip(series.years.tolist(), series.months.tolist(), strict=True)], dtype=float)
    classifications = compute_djf_classifications(
        [2008, 2010, 2016, 2017],
        years=series.years,
        months=series.months,
        nino12_anom=series.nino12_anom,
        nino4_anom=series.nino4_anom,
        oni_monthly=oni_monthly,
    )
    by_year = {c.target_year: c for c in classifications}
    assert by_year[2016].stratum == "el_nino_ep"
    assert by_year[2010].stratum == "el_nino_cp"
    assert by_year[2008].stratum == "la_nina"
    assert by_year[2017].stratum == "neutral"


@requires_real
def test_real_observed_walk_forward_by_band() -> None:
    # Sin assert de signo: el Δ observado se reporta tal cual en la ref. 25;
    # aquí se exige el plumbing por banda y la declaración n<3 por estrato.
    import pandas as pd

    from mal_data_climate.evaluation.real_data import align_enso, load_real_precip
    from mal_data_climate.ml.eani_cani import load_oistt_monthly
    from mal_data_climate.ml.enso_flavors import evaluate_observed_flavor_walk_forward

    sst_data = load_oistt_monthly(_SST_PATH)
    precip = load_real_precip(_CHIRPS_CACHE, start="2000-01-01", end="2020-12-01")
    oni_frame = pd.read_csv(_ONI_PATH)
    sst_dates = pd.to_datetime({"year": sst_data.years, "month": sst_data.months, "day": np.ones(sst_data.years.size, dtype=int)})
    oni_monthly = align_enso(oni_frame, sst_dates)
    cpc = load_ersst_nino(_CPC_PATH)
    cpc_lookup12 = {(int(y), int(m)): float(v) for y, m, v in zip(cpc.years.tolist(), cpc.months.tolist(), cpc.nino12_anom.tolist(), strict=True)}
    cpc_lookup4 = {(int(y), int(m)): float(v) for y, m, v in zip(cpc.years.tolist(), cpc.months.tolist(), cpc.nino4_anom.tolist(), strict=True)}
    nino12_monthly = np.array([cpc_lookup12[(int(y), int(m))] for y, m in zip(sst_data.years.tolist(), sst_data.months.tolist(), strict=True)], dtype=float)
    nino4_monthly = np.array([cpc_lookup4[(int(y), int(m))] for y, m in zip(sst_data.years.tolist(), sst_data.months.tolist(), strict=True)], dtype=float)
    precip_months = np.asarray([int(d.month) for d in precip.dates], dtype=np.int64)
    precip_years = np.asarray([int(d.year) for d in precip.dates], dtype=np.int64)
    results = evaluate_observed_flavor_walk_forward(
        sst_data.sst,
        sst_data.latitudes,
        sst_data.longitudes,
        sst_data.months,
        sst_data.years,
        oni_monthly,
        nino12_monthly,
        nino4_monthly,
        precip.precip_by_biome,
        precip_months,
        precip_years,
        precip.imputed_by_biome,
    )
    assert set(results) == {"coastal", "forest", "savanna"}
    for result in results.values():
        assert result.model_names == MODEL_NAMES
        assert result.test_years.size >= 3
        assert sum(result.n_by_stratum.values()) == result.test_years.size
        # El estrato EP nunca alcanza n≥3 en el periodo conjunto disponible.
        assert result.crpss_by_stratum["el_nino_ep"]["atl3_oni"] is None
        assert np.all(np.isfinite(result.crps_climatology_by_year))
        for crps_values in result.crps_by_model.values():
            assert np.all(np.isfinite(crps_values))
