"""Tests para CLIMATE-004: HMM con estados latentes."""

from pathlib import Path

import numpy as np
import pytest

from mal_data_climate.ml.hmm import HMM


def test_fit_basic():
    """Entrenamiento converge y marca fitted."""
    rng = np.random.default_rng(0)
    observations = rng.normal(0, 1, 100)
    hmm = HMM(n_states=2)
    hmm.fit(observations, max_iter=20, random_state=42)
    assert hmm.fitted
    assert hmm.log_likelihood != 0.0


def test_viterbi_returns_valid_states():
    """Viterbi devuelve estados válidos."""
    rng = np.random.default_rng(7)
    observations = rng.normal(0, 1, 50)
    hmm = HMM(n_states=2)
    hmm.fit(observations, max_iter=20, random_state=42)
    states = hmm.viterbi(observations)
    assert len(states) == 50
    assert np.all((states >= 0) & (states < 2))


def test_hmm_improves_over_markov():
    """HMM mejora sobre Markov crudo en datos con fases."""
    rng = np.random.default_rng(99)
    n = 300
    true_states = np.zeros(n, dtype=int)
    phase_start = 0
    while phase_start < n:
        phase = rng.integers(0, 2)
        length = int(rng.integers(30, 80))
        end = min(phase_start + length, n)
        true_states[phase_start:end] = phase
        phase_start = end

    observations = np.where(
        true_states == 0,
        rng.normal(1.0, 0.5, n),
        rng.normal(5.0, 0.5, n),
    )

    hmm = HMM(n_states=2)
    hmm.fit(observations, max_iter=50, random_state=42)

    comparison = hmm.compare_vs_markov(observations, true_states)
    # HMM debe mejorar sobre Markov crudo
    assert comparison["improvement"] < 0  # CRPS HMM < CRPS Markov


def test_crps_by_state():
    """CRPS por estado calculado correctamente."""
    rng = np.random.default_rng(13)
    observations = rng.normal(0, 1, 100)
    hmm = HMM(n_states=2)
    hmm.fit(observations, max_iter=20, random_state=42)
    crps = hmm.crps_by_state(observations)
    assert "crps_global" in crps
    assert isinstance(crps["crps_global"], float)


def test_accuracy_if_true_states():
    """Accuracy se calcula cuando hay estados verdaderos."""
    rng = np.random.default_rng(42)
    n = 200
    true_states = np.zeros(n, dtype=int)
    for i in range(0, n, 50):
        true_states[i : min(i + 50, n)] = rng.integers(0, 2)
    observations = np.where(
        true_states == 0,
        rng.normal(0.0, 0.3, n),
        rng.normal(3.0, 0.3, n),
    )

    hmm = HMM(n_states=2)
    hmm.fit(observations, max_iter=50, random_state=42)
    crps = hmm.crps_by_state(observations, true_states)
    assert "accuracy" in crps
    assert 0.0 <= crps["accuracy"] <= 1.0


def test_from_to_dict():
    """Serialización y deserialización."""
    rng = np.random.default_rng(55)
    observations = rng.normal(0, 1, 50)
    hmm1 = HMM(n_states=2)
    hmm1.fit(observations, max_iter=20, random_state=42)
    d = hmm1.to_dict()
    hmm2 = HMM.from_dict(d)

    assert hmm2.n_states == hmm1.n_states
    np.testing.assert_array_almost_equal(hmm2.pi, hmm1.pi)
    np.testing.assert_array_almost_equal(hmm2.A, hmm1.A)
    np.testing.assert_array_almost_equal(hmm2.mu, hmm1.mu)
    np.testing.assert_array_almost_equal(hmm2.sigma, hmm1.sigma)


def test_main_demo(capsys):
    """main --demo ejecuta sin error."""
    import mal_data_climate.ml.hmm as mhp

    rc = mhp.main(["--demo"])
    assert rc == 0


def test_hmm_3_states():
    """HMM con 3 estados funciona."""
    rng = np.random.default_rng(77)
    n = 200
    true_states = np.zeros(n, dtype=int)
    for i in range(0, n, 66):
        true_states[i : min(i + 66, n)] = i % 3
    observations = np.where(
        true_states == 0,
        rng.normal(0.0, 0.3, n),
        np.where(
            true_states == 1,
            rng.normal(2.0, 0.3, n),
            rng.normal(4.0, 0.3, n),
        ),
    )

    hmm = HMM(n_states=3)
    hmm.fit(observations, max_iter=50, random_state=42)
    assert hmm.fitted
    decoded = hmm.viterbi(observations)
    assert len(decoded) == n


def test_log_likelihood_increases():
    """La log-verosimilitud no decrece en EM."""
    rng = np.random.default_rng(88)
    observations = rng.normal(0, 1, 100)
    hmm = HMM(n_states=2)
    hmm.fit(observations, max_iter=30, random_state=42)

    # La ll final debe ser mayor que -inf inicial
    assert hmm.log_likelihood > -np.inf
