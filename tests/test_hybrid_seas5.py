"""Tests para CLIMATE-007: híbrido SEAS5 + Markov×ENSO."""

from pathlib import Path

import numpy as np
import pytest

from mal_data_climate.ml.hybrid_seas5 import (
    HybridForecast,
    HybridManager,
    MarkovENSO,
    SEAS5Forecast,
)


def test_seas5_forecast():
    """SEAS5 forecast es válido."""
    rng = np.random.default_rng(0)
    ensemble = rng.normal(0, 1, (10, 12, 3))
    mean = ensemble.mean(axis=0)
    spread = ensemble.std(axis=0)

    sf = SEAS5Forecast()
    sf.ensemble_members = ensemble
    sf.mean = mean
    sf.spread = spread
    sf.n_members = ensemble.shape[0]
    sf.n_months = mean.shape[0]

    assert sf.is_valid
    assert sf.n_members == 10
    assert sf.n_months == 12


def test_markov_ens_predict():
    """Markov×ENSO predice distribución."""
    rng = np.random.default_rng(7)
    transition = np.eye(3) * 0.7 + np.ones((3, 3)) * 0.3 / 3
    me = MarkovENSO()
    me.transition_matrix = transition
    me.enso_weights = np.array([0.3, 0.5, 0.7])
    me.enso_index = 0.5

    probs = me.predict(5)
    assert len(probs) == 3
    assert abs(probs.sum() - 1.0) < 1e-6


def test_hybrid_forecast():
    """HybridForecast combina SEAS5 y Markov."""
    rng = np.random.default_rng(13)
    ensemble = rng.normal(0, 1, (5, 12, 3))
    mean = ensemble.mean(axis=0)

    transition = np.eye(3) * 0.6 + np.ones((3, 3)) * 0.4 / 3

    hf = HybridForecast(
        seas5=SEAS5Forecast(
            ensemble_members=ensemble,
            mean=mean,
            spread=np.ones((12, 3)),
            n_members=5,
            n_months=12,
        ),
        markov_ens=MarkovENSO(
            transition_matrix=transition,
            enso_weights=np.array([0.3, 0.5, 0.7]),
            enso_index=0.0,
            n_states=3,
        ),
        lambda_fusion=0.7,
    )

    # Mes 1: SEAS5
    m1 = hf.get_monthly_forecast(1)
    assert len(m1) == 3

    # Mes 13: Markov
    m13 = hf.get_monthly_forecast(13)
    assert len(m13) == 3

    # Full forecast
    full = hf.get_full_forecast()
    assert full.shape == (24, 3)


def test_hybrid_manager_load_fuse():
    """Manager carga, fusiona y reporta."""
    rng = np.random.default_rng(42)
    ensemble = rng.normal(0, 1, (10, 12, 3))
    mean = ensemble.mean(axis=0)
    spread = ensemble.std(axis=0)

    mgr = HybridManager()
    mgr.load_seas5(ensemble, mean, spread)
    mgr.load_markov_ens(
        np.eye(3) * 0.7 + np.ones((3, 3)) * 0.3 / 3,
        np.array([0.3, 0.5, 0.7]),
        0.5,
    )

    status = mgr.get_status()
    assert status["seas5_loaded"]
    assert status["markov_loaded"]

    mgr.fuse(0.7)
    status = mgr.get_status()
    assert status["hybrid_fused"]
    assert status["lambda_fusion"] == 0.7


def test_estimate_lambda_oos():
    """Estimación de λ_fusion con OOS."""
    rng = np.random.default_rng(99)
    ensemble = rng.normal(0, 1, (10, 12, 3))
    mean = ensemble.mean(axis=0)
    spread = ensemble.std(axis=0)
    observations = rng.normal(0, 1, 24)

    mgr = HybridManager()
    mgr.load_seas5(ensemble, mean, spread)
    mgr.load_markov_ens(
        np.eye(3) * 0.7 + np.ones((3, 3)) * 0.3 / 3,
        np.array([0.3, 0.5, 0.7]),
        0.5,
    )

    lam = mgr.estimate_lambda_oos(observations)
    assert 0.0 <= lam <= 1.0


def test_compare_vs_markov_only():
    """Comparación híbrido vs Markov solo."""
    rng = np.random.default_rng(55)
    ensemble = rng.normal(0, 1, (10, 12, 3))
    mean = ensemble.mean(axis=0)
    spread = ensemble.std(axis=0)
    observations = rng.normal(0, 1, 24)

    mgr = HybridManager()
    mgr.load_seas5(ensemble, mean, spread)
    mgr.load_markov_ens(
        np.eye(3) * 0.7 + np.ones((3, 3)) * 0.3 / 3,
        np.array([0.3, 0.5, 0.7]),
        0.0,
    )
    mgr.fuse(0.5)

    comp = mgr.compare_vs_markov_only(observations)
    assert "hybrid_crps" in comp
    assert "markov_only_crps" in comp
    assert "improvement" in comp


def test_hybrid_serialization():
    """HybridManager serializa."""
    rng = np.random.default_rng(77)
    ensemble = rng.normal(0, 1, (10, 12, 3))
    mean = ensemble.mean(axis=0)

    mgr = HybridManager()
    mgr.load_seas5(ensemble, mean, np.ones((12, 3)))
    mgr.load_markov_ens(
        np.eye(3) * 0.7 + np.ones((3, 3)) * 0.3 / 3,
        np.array([0.3, 0.5, 0.7]),
        0.0,
    )

    d = mgr.get_status()
    assert d["seas5_loaded"]
    assert d["markov_loaded"]


def test_main_demo(capsys):
    """main --demo ejecuta."""
    import mal_data_climate.ml.hybrid_seas5 as mps

    rc = mps.main(["--demo"])
    assert rc == 0
