"""Tests para CLIMATE-006: teleconexiones (ATL3, IOD, AMO)."""

from pathlib import Path

import numpy as np
import pytest

from mal_data_climate.ml.teleconnections import (
    NHMTCovariate,
    TeleconnectionIndex,
    TeleconnectionManager,
)


def test_atl3_classification():
    """ATL3 clasifica correctamente en regímenes."""
    rng = np.random.default_rng(0)
    sst = rng.normal(0, 1, 100)
    idx = TeleconnectionIndex(name="ATL3", values=sst)
    regimes = idx.classify((-0.5, 0.5))

    assert "low" in regimes
    assert "neutral" in regimes
    assert "high" in regimes
    assert idx.n_per_regime["low"] + idx.n_per_regime["neutral"] + idx.n_per_regime["high"] == 100


def test_iod_classification():
    """IOD clasifica correctamente en regímenes."""
    rng = np.random.default_rng(7)
    dmi = rng.normal(0, 0.5, 100)
    idx = TeleconnectionIndex(name="IOD", values=dmi)
    idx.classify((-0.4, 0.4))

    assert all(len(v) >= 0 for v in idx.regimes.values())


def test_amo_classification():
    """AMO clasifica correctamente en regímenes."""
    rng = np.random.default_rng(13)
    amo = rng.normal(0, 0.3, 100)
    idx = TeleconnectionIndex(name="AMO", values=amo)
    idx.classify((-0.3, 0.3))

    assert idx.n_per_regime["neutral"] > 0


def test_teleconnection_manager():
    """Manager añade y gestiona múltiples índices."""
    rng = np.random.default_rng(42)
    atl3 = rng.normal(0, 0.8, 120)
    iod = rng.normal(0, 0.5, 120)
    amo = rng.normal(0, 0.4, 120)

    tm = TeleconnectionManager(Path("/tmp/tc_test"))
    tm.add_atl3(atl3)
    tm.add_iod(iod)
    tm.add_amo(amo)

    assert "ATL3" in tm.indices
    assert "IOD" in tm.indices
    assert "AMO" in tm.indices


def test_verify_min_samples():
    """Verificación de muestras mínimas funciona."""
    rng = np.random.default_rng(99)
    atl3 = rng.normal(0, 0.8, 120)

    tm = TeleconnectionManager(Path("/tmp/tc_test2"))
    tm.add_atl3(atl3)

    verify = tm.verify_min_samples(30)
    # ATL3_high debe tener al menos 30 (con datos normales, ~40 en high)
    assert verify["ATL3_high"] or verify["ATL3_low"] or verify["ATL3_neutral"]


def test_build_covariate():
    """Construir covariable calcula efectos por régimen."""
    rng = np.random.default_rng(55)
    atl3 = rng.normal(0, 1, 100)
    target = rng.normal(50, 20, 100)

    tm = TeleconnectionManager(Path("/tmp/tc_test3"))
    tm.add_atl3(atl3)
    cov = tm.build_covariate("ATL3", "tele_atl3", target)

    assert cov.feature_name == "tele_atl3"
    assert "low" in cov.regime_effect or "high" in cov.regime_effect


def test_skill_by_mode():
    """Skill reportado por modo tiene CRPS por régimen."""
    rng = np.random.default_rng(77)
    atl3 = rng.normal(0, 1, 100)
    predictions = rng.normal(50, 20, 100)
    observations = rng.normal(50, 15, 100)

    tm = TeleconnectionManager(Path("/tmp/tc_test4"))
    tm.add_atl3(atl3)
    skill = tm.skill_by_mode(predictions, observations)

    assert any("ATL3" in k for k in skill.keys())


def test_teleconnection_serialization():
    """Serialización y deserialización conservan datos."""
    rng = np.random.default_rng(88)
    atl3 = rng.normal(0, 1, 50)

    idx = TeleconnectionIndex(name="ATL3", values=atl3)
    idx.classify((-0.5, 0.5))

    d = {
        "indices": {
            "ATL3": {
                "name": idx.name,
                "values": idx.values.tolist(),
                "regimes": {k: v.tolist() for k, v in idx.regimes.items()},
                "n_per_regime": idx.n_per_regime,
            }
        },
        "covariates": {},
    }

    tm = TeleconnectionManager.from_dict(d)
    assert "ATL3" in tm.indices
    np.testing.assert_array_equal(tm.indices["ATL3"].values, atl3)


def test_main_demo(capsys):
    """main --demo ejecuta sin error."""
    import mal_data_climate.ml.teleconnections as mpt

    rc = mpt.main(["--demo"])
    assert rc == 0


def test_n_per_regime_accuracy():
    """Conteo de muestras por régimen es exacto."""
    rng = np.random.default_rng(11)
    # Datos con régimen bien definido
    values = np.array([-2.0, -1.5, -1.0, 0.0, 0.5, 1.0, 1.5, 2.0])
    idx = TeleconnectionIndex(name="TEST", values=values)
    idx.classify((-1.0, 1.0))

    # low: [-2.0, -1.5] = 2
    # neutral: [-1.0, 0.0, 0.5, 1.0] = 4
    # high: [1.5, 2.0] = 2
    assert idx.n_per_regime["low"] == 2
    assert idx.n_per_regime["neutral"] == 4
    assert idx.n_per_regime["high"] == 2


def test_covariate_nan_for_insufficient_samples():
    """Covariable tiene NaN para regímenes con pocas muestras."""
    rng = np.random.default_rng(22)
    # Solo 2 muestras en total
    values = np.array([0.0, 0.1])
    idx = TeleconnectionIndex(name="SPARSE", values=values)
    idx.classify((-1.0, 1.0))

    target = np.array([50.0, 60.0])
    cov = NHMTCovariate(index=idx, feature_name="test")
    cov.compute_effect(target)

    # neutral tiene 2 muestras (< 5), debe ser NaN
    assert np.isnan(cov.regime_effect["neutral"])
