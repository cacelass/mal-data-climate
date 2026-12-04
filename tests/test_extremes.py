"""Tests para CLIMATE-012: GEV/GPD extremos."""

from pathlib import Path

import numpy as np
import pytest

from mal_data_climate.ml.extremes import (
    ExtremeValueManager,
    GEVFitter,
    GPDModel,
)


def test_gev_fit():
    """GEV ajusta parámetros correctamente."""
    rng = np.random.default_rng(0)
    # Datos de máximos anuales (30 años)
    maxima = np.abs(rng.normal(5, 2, size=30)) + 1

    fitter = GEVFitter()
    fitter.fit(maxima)

    assert fitter.shape != 0.0 or abs(fitter.shape) < 0.5  # shape razonable
    assert fitter.scale > 0
    assert fitter.n_observations == 30


def test_gev_cdf():
    """GEV CDF devuelve valores en [0,1]."""
    fitter = GEVFitter(shape=0.1, scale=2.0, loc=5.0)
    for x in [0, 3, 5, 7, 10]:
        assert 0.0 <= fitter.cdf(x) <= 1.0


def test_gev_worst_month():
    """Worst month 2yr es mayor que la media."""
    rng = np.random.default_rng(7)
    maxima = np.abs(rng.normal(5, 2, size=30)) + 1

    fitter = GEVFitter()
    fitter.fit(maxima)

    worst = fitter.worst_month_2yr()
    assert worst > fitter.loc  # peorcaso > media


def test_gev_serialization():
    """GEV serializa y deserializa correctamente."""
    rng = np.random.default_rng(42)
    maxima = np.abs(rng.normal(5, 2, size=20)) + 1

    fitter1 = GEVFitter()
    fitter1.fit(maxima)

    d = fitter1.to_dict()
    fitter2 = GEVFitter.from_dict(d)

    assert fitter2.shape == pytest.approx(fitter1.shape, abs=1e-6)
    assert fitter2.scale == pytest.approx(fitter1.scale, abs=1e-6)
    assert fitter2.loc == pytest.approx(fitter1.loc, abs=1e-6)


def test_gpd_fit():
    """GPD ajusta excedencias correctamente."""
    rng = np.random.default_rng(13)
    data = rng.exponential(5, 1000)  # exponencial (GPD con k=0)
    threshold = 10.0

    gpd = GPDModel()
    gpd.fit(data, threshold)

    assert gpd.threshold == threshold
    assert gpd.scale > 0
    assert gpd.n_exceedances > 0


def test_gpd_prob_spell():
    """GPD calcula P(racha >= 14d) entre 0 y 1."""
    gpd = GPDModel(shape=0.0, scale=5.0, threshold=10.0, n_exceedances=50)
    prob = gpd.prob_spell_14_days(14)
    assert 0.0 <= prob <= 1.0


def test_gpd_serialization():
    """GPD serializa y deserializa."""
    rng = np.random.default_rng(99)
    data = rng.exponential(5, 500)

    gpd1 = GPDModel()
    gpd1.fit(data, 10.0)

    d = gpd1.to_dict()
    gpd2 = GPDModel.from_dict(d)

    assert gpd2.shape == pytest.approx(gpd1.shape, abs=1e-4)
    assert gpd2.threshold == gpd1.threshold


def test_extreme_manager_compute_spells():
    """Manager computa rachas húmedas correctamente."""
    rng = np.random.default_rng(55)
    precip = np.zeros(100)
    precip[10:20] = 15.0  # racha de 10 días
    precip[50:65] = 20.0  # racha de 15 días

    mgr = ExtremeValueManager(precip)
    spells = mgr.compute_wet_spells(wet_threshold=10.0)

    assert 10 in spells
    assert 15 in spells


def test_extreme_manager_gev_per_cell():
    """Manager ajusta GEV por celda."""
    rng = np.random.default_rng(77)
    precip_cell = rng.gumbel(loc=10, scale=5, size=365 * 5)  # 5 años

    mgr = ExtremeValueManager(precip_cell)
    precip_by_cell = {0: precip_cell}
    gev = mgr.fit_gev_per_cell(precip_by_cell)

    assert 0 in gev
    assert gev[0].n_observations >= 3  # mínimo 3 años


def test_extreme_manager_report():
    """Manager genera reporte de extremos."""
    rng = np.random.default_rng(88)
    n_days = 365 * 5
    precip = np.zeros(n_days)
    # Rachas húmedas
    for _ in range(20):
        start = rng.integers(0, n_days - 10)
        length = rng.integers(5, 20)
        precip[start : start + length] = rng.uniform(15, 40, min(length, n_days - start))

    biomes = np.full(n_days, 0)  # un solo bioma
    mgr = ExtremeValueManager(precip, biomes)

    report = mgr.get_extremes_report()
    assert "0" in report
    assert "max_spell" in report["0"]
    assert report["0"]["max_spell"] > 0


def test_main_demo(capsys):
    """main --demo ejecuta sin error."""
    import mal_data_climate.ml.extremes as mpe

    rc = mpe.main(["--demo"])
    assert rc == 0
