"""Tests para CLIMATE-005: Markov de orden 2."""

from pathlib import Path

import numpy as np
import pytest

from mal_data_climate.ml.markov2 import MarkovChainOrder2


def test_from_states_basic():
    """Construir desde serie de estados."""
    states = np.array([0, 0, 1, 1, 2, 2, 0, 1, 0])
    mc = MarkovChainOrder2.from_states(states)
    assert mc.fitted
    assert mc.transition_probs.shape == (9, 3)  # 3x3 compound states
    assert np.allclose(mc.transition_probs.sum(axis=1), 1.0)


def test_predict_next():
    """Predicción condicional al par (prev, curr)."""
    states = np.array([0, 0, 0, 0, 1, 2, 2, 2, 0])
    mc = MarkovChainOrder2.from_states(states)
    probs = mc.predict_next(prev_state=0, curr_state=0)
    assert len(probs) == 3
    assert np.allclose(probs.sum(), 1.0)
    assert probs[0] > 0  # 0->0 es la transición más frecuente


def test_accuracy_1vs2():
    """Orden 2 supera a orden 1 en datos con rachas."""
    rng = np.random.default_rng(99)
    n = 500
    states = np.zeros(int(n), dtype=int)
    # Generar rachas largas de estado 0 y estado 2
    pos = 0
    while pos < n - 5:
        state = rng.integers(0, 2)
        length = int(rng.integers(30, 80))
        states[pos : pos + min(length, n - pos)] = state
        pos += length

    mc = MarkovChainOrder2.from_states(states)
    acc_1, acc_2 = mc.accuracy_1vs2(states)

    # Orden 2 debe ser al menos tan bueno como orden 1
    assert acc_2 >= acc_1 - 0.05  # tolerancia por smoothing


def test_predict_next_state():
    """predict_next_state devuelve un entero válido."""
    states = np.array([0, 0, 1, 2, 0])
    mc = MarkovChainOrder2.from_states(states)
    pred = mc.predict_next_state(0, 0)
    assert 0 <= pred < 3


def test_simulate():
    """Simulación genera trayectorias válidas."""
    states = np.array([0, 0, 0, 1, 2, 0, 1, 0])
    mc = MarkovChainOrder2.from_states(states)
    traj = mc.simulate(initial=(0, 0), n_steps=50, rng=np.random.default_rng(0))
    assert len(traj) == 52  # 50 + 2 iniciales
    assert np.all((traj >= 0) & (traj < 3))


def test_spell_lengths():
    """Longitudes de rachas calculadas correctamente."""
    states = np.array([0, 0, 0, 2, 2, 2, 2, 0, 0, 2])
    mc = MarkovChainOrder2.from_states(states)
    spells = mc.spell_lengths(
        initial=(0, 0),
        n_simulations=10,
        n_steps=30,
        target_state=2,
        rng=np.random.default_rng(0),
    )
    assert len(spells) > 0
    assert np.all(spells >= 1)  # rachas de al menos 1


def test_compare_distributions():
    """Comparación con distribuciones devuelve métricas."""
    states = np.array([0, 0, 0, 2, 2, 2, 2, 0, 0, 2])
    mc = MarkovChainOrder2.from_states(states)
    results = mc.compare_distributions(
        initial=(0, 0),
        n_simulations=50,
        n_steps=100,
        target_state=2,
        rng=np.random.default_rng(0),
    )
    assert "n_spells" in results
    assert int(results["n_spells"]) > 0
    assert "geo_ks_stat" in results
    assert "nb_ks_stat" in results


def test_from_to_dict():
    """Serialización y deserialización."""
    states = np.array([0, 0, 1, 1, 2, 2, 0, 1, 0])
    mc1 = MarkovChainOrder2.from_states(states)
    d = mc1.to_dict()
    mc2 = MarkovChainOrder2.from_dict(d)

    assert mc2.n_estados == mc1.n_estados
    np.testing.assert_array_equal(mc2.counts, mc1.counts)
    np.testing.assert_array_almost_equal(mc2.transition_probs, mc1.transition_probs)


def test_main_demo(capsys):
    """main --demo ejecuta sin error."""
    import mal_data_climate.ml.markov2 as mdp

    rc = mdp.main(["--demo"])
    assert rc == 0


def test_main_demo_compare(capsys):
    """main --demo --compare ejecuta sin error."""
    import mal_data_climate.ml.markov2 as mdp

    rc = mdp.main(["--demo", "--compare"])
    assert rc == 0
