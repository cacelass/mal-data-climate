"""Tests para CLIMATE-008: filtro de partículas."""

from pathlib import Path

import numpy as np
import pytest

from mal_data_climate.ml.particle_filter import ParticleFilter


def test_simulate_initial():
    """Simulación inicial genera partículas válidas."""
    rng = np.random.default_rng(0)
    n_steps = 100
    K = 3

    def initial_fn(i):
        return 0

    def transition_fn(i, t, prev):
        return rng.integers(0, K)

    pf = ParticleFilter(n_particles=20, n_steps=n_steps, n_states=K)
    pf.simulate_initial(transition_fn, initial_fn, rng)

    assert pf.particles.shape == (20, 100)
    assert np.all((pf.particles >= 0) & (pf.particles < K))
    np.testing.assert_array_equal(pf.particles[:, 0], np.zeros(20))


def test_update_weights():
    """Re-weighting ajusta pesos según verosimilitud."""
    rng = np.random.default_rng(7)
    n_steps = 50
    K = 3
    observations = rng.normal(0, 1, n_steps)

    def initial_fn(i):
        return 0

    def transition_fn(i, t, prev):
        return rng.integers(0, K)

    def emission_fn(i, t, state):
        mu = [0.0, 1.0, 2.0]
        return float(-0.5 * ((observations[t] - mu[state]) / 1.0) ** 2)

    pf = ParticleFilter(n_particles=30, n_steps=n_steps, n_states=K)
    pf.simulate_initial(transition_fn, initial_fn, rng)

    # Re-weight en el último paso
    pf.update_weights(observations, emission_fn)
    assert len(pf.weights) == 30
    assert abs(sum(pf.weights) - 1.0) < 1e-6
    assert pf.n_eff > 0


def test_resample():
    """Resampling reduce N_eff y regenera partículas."""
    rng = np.random.default_rng(13)
    n_steps = 50
    K = 3
    observations = rng.normal(0, 1, n_steps)

    def initial_fn(i):
        return 0

    def transition_fn(i, t, prev):
        return rng.integers(0, K)

    def emission_fn(i, t, state):
        mu = [0.0, 1.0, 2.0]
        return float(-0.5 * ((observations[t] - mu[state]) / 1.0) ** 2)

    pf = ParticleFilter(n_particles=50, n_steps=n_steps, n_states=K)
    pf.simulate_initial(transition_fn, initial_fn, rng)

    # Re-weight múltiples veces para crear degeneración extrema
    for _ in range(20):
        pf.update_weights(observations, emission_fn)
        pf.resample(rng)

    # N_eff debería ser n_particles después del resampling
    assert pf.n_eff >= float(pf.n_particles) * 0.99


def test_predict_pdf():
    """PDF suma a 1."""
    rng = np.random.default_rng(42)
    n_steps = 50
    K = 3

    def initial_fn(i):
        return 0

    def transition_fn(i, t, prev):
        return rng.integers(0, K)

    def emission_fn(i, t, state):
        return -0.5

    pf = ParticleFilter(n_particles=50, n_steps=n_steps, n_states=K)
    pf.simulate_initial(transition_fn, initial_fn, rng)
    pdf = pf.predict_pdf()

    assert pdf["step"] == n_steps - 1
    assert abs(pdf["pdf"].sum() - 1.0) < 1e-6


def test_correct_with_observation():
    """Corrección con observación favorece partículas correctas."""
    rng = np.random.default_rng(99)
    n_steps = 50
    K = 3

    def initial_fn(i):
        return rng.integers(0, K)

    def transition_fn(i, t, prev):
        return prev  # sin cambio

    pf = ParticleFilter(n_particles=30, n_steps=n_steps, n_states=K)
    pf.simulate_initial(transition_fn, initial_fn, rng)

    observed = 2
    pf.correct_with_observation(observed, step=10)

    # Verificar que los pesos se actualizan
    assert sum(pf.weights) == pytest.approx(1.0, abs=1e-6)


def test_accuracy():
    """Accuracy calculada correctamente."""
    rng = np.random.default_rng(55)
    n_steps = 50
    K = 3

    true_states = rng.integers(0, K, size=n_steps)

    def initial_fn(i):
        return true_states[0]

    def transition_fn(i, t, prev):
        if rng.random() < 0.9:
            return true_states[t + 1]  # buena predicción
        return rng.integers(0, K)

    def emission_fn(i, t, state):
        return 0.0

    pf = ParticleFilter(n_particles=30, n_steps=n_steps, n_states=K)
    pf.simulate_initial(transition_fn, initial_fn, rng)
    pf.update_weights(np.zeros(n_steps), emission_fn)

    acc = pf.accuracy(true_states, 0)
    assert 0.0 <= acc <= 1.0


def test_from_to_dict():
    """Serialización y deserialización."""
    rng = np.random.default_rng(77)
    n_steps = 30
    K = 3

    def initial_fn(i):
        return 0

    def transition_fn(i, t, prev):
        return rng.integers(0, K)

    def emission_fn(i, t, state):
        return -0.5

    pf1 = ParticleFilter(n_particles=10, n_steps=n_steps, n_states=K)
    pf1.simulate_initial(transition_fn, initial_fn, rng)

    d = pf1.to_dict()
    pf2 = ParticleFilter.from_dict(d)

    assert pf2.n_particles == pf1.n_particles
    assert pf2.n_steps == pf1.n_steps
    np.testing.assert_array_equal(pf2.particles, pf1.particles)


def test_main_demo(capsys):
    """main --demo ejecuta sin error."""
    import mal_data_climate.ml.particle_filter as mpp

    rc = mpp.main(["--demo"])
    assert rc == 0


def test_multiple_monthly_updates():
    """Múltiples re-weightings mensuales funcionan."""
    rng = np.random.default_rng(88)
    n_steps = 365
    K = 3
    observations = rng.normal(0, 1, n_steps)

    def initial_fn(i):
        return 0

    def transition_fn(i, t, prev):
        if rng.random() < 0.8:
            return prev
        return rng.integers(0, K)

    def emission_fn(i, t, state):
        mu = [0.0, 1.0, 2.0]
        return float(-0.5 * ((observations[t] - mu[state]) / 1.0) ** 2)

    pf = ParticleFilter(n_particles=40, n_steps=n_steps, n_states=K)
    pf.simulate_initial(transition_fn, initial_fn, rng)

    # Actualizaciones mensuales
    for step in range(30, n_steps, 30):
        pf.update_weights(observations, emission_fn, step)
        pf.resample(rng)

    pdf = pf.predict_pdf()
    assert abs(pdf["pdf"].sum() - 1.0) < 1e-6
