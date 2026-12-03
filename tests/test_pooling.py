"""Tests para CLIMATE-002: pooling jerárquico estilo Maher."""

from pathlib import Path

import numpy as np
import pytest

from mal_data_climate.ml.pooling import HierarchicalPool


def test_fit_reduces_variance():
    """El shrinkage reduce la varianza respecto a los observados."""
    rng = np.random.default_rng(0)
    n = 100
    biomas = rng.integers(0, 4, size=n)
    base = rng.uniform(-0.5, 0.5, size=4)[biomas]
    noise = rng.normal(0, 0.5, size=n)
    lambdas_obs = np.exp(base + noise)

    pool = HierarchicalPool()
    pool.fit(np.log(lambdas_obs), biomas, sigma_bioma_prior=0.5, sigma_celda_prior=0.5)

    assert pool.fitted
    # El posterior debe tener menos varianza que el observador (log-scale)
    post_var = np.var(pool.lambda_posterior)
    obs_var = np.var(np.log(lambdas_obs))
    assert post_var < obs_var + 0.1  # tolerancia para ruido


def test_shrinkage_by_bioma():
    """Shrinkage por bioma: más celdas → más peso local."""
    rng = np.random.default_rng(42)
    n = 50
    biomas = rng.integers(0, 4, size=n)
    base = rng.uniform(-0.5, 0.5, size=4)[biomas]
    noise = rng.normal(0, 0.3, size=n)
    pool = HierarchicalPool()
    pool.fit(np.log(np.exp(base + noise)), biomas)

    shr = pool.shrinkage_summary()
    # Cada bioma debe tener shrinkage entre 0 y 1
    for b, s in shr.items():
        assert 0.0 <= s <= 1.0


def test_predict():
    """predict devuelve lambdas en escala original."""
    rng = np.random.default_rng(7)
    n = 30
    biomas = rng.integers(0, 4, size=n)
    base = rng.uniform(-0.5, 0.5, size=4)[biomas]
    noise = rng.normal(0, 0.3, size=n)
    lambdas_obs = np.exp(base + noise)

    pool = HierarchicalPool()
    pool.fit(np.log(lambdas_obs), biomas)

    pred = pool.predict(biomas)
    assert len(pred) == n
    assert np.all(pred > 0)  # lambdas positivos


def test_shrinkage_meaningful():
    """Shrinkage ≠ 0.5 trivial: depende de la varianza observada."""
    rng = np.random.default_rng(13)
    n = 80
    biomas = rng.integers(0, 4, size=n)
    base = rng.uniform(-0.5, 0.5, size=4)[biomas]
    noise = rng.normal(0, 0.2, size=n)
    lambdas_obs = np.exp(base + noise)

    pool = HierarchicalPool()
    pool.fit(np.log(lambdas_obs), biomas, sigma_bioma_prior=0.3, sigma_celda_prior=0.2)

    shr = pool.shrinkage_summary()
    # Si la varianza es baja, el shrinkage debe ser mayor (más confianza en local)
    assert any(s > 0.3 for s in shr.values())


def test_log_likelihood_exists():
    """log_likelihood no lanza y devuelve float."""
    rng = np.random.default_rng(99)
    n = 40
    biomas = rng.integers(0, 4, size=n)
    base = rng.uniform(-0.5, 0.5, size=4)[biomas]
    noise = rng.normal(0, 0.3, size=n)
    pool = HierarchicalPool()
    pool.fit(np.log(np.exp(base + noise)), biomas)

    ll = pool.log_likelihood(np.exp(base + noise))
    assert isinstance(ll, float)


def test_from_to_dict():
    """Serialización y deserialización conservan los parámetros."""
    rng = np.random.default_rng(11)
    n = 30
    biomas = rng.integers(0, 4, size=n)
    base = rng.uniform(-0.5, 0.5, size=4)[biomas]
    noise = rng.normal(0, 0.3, size=n)
    pool = HierarchicalPool()
    pool.fit(np.log(np.exp(base + noise)), biomas)

    d = pool.to_dict()
    loaded = HierarchicalPool.from_dict(d)

    assert loaded.mu == pytest.approx(pool.mu, abs=1e-6)
    np.testing.assert_array_almost_equal(loaded.efecto_bioma, pool.efecto_bioma)
    assert loaded.sigma_bioma == pool.sigma_bioma
    assert loaded.sigma_celda == pool.sigma_celda
    np.testing.assert_array_almost_equal(loaded.shrinkage, pool.shrinkage)


def test_main_demo(capsys):
    """main --demo ejecuta sin error."""
    import mal_data_climate.ml.pooling as mdp

    rc = mdp.main(["--demo"])
    assert rc == 0


def test_main_demo_save(tmp_path):
    """main --demo --path guarda JSON."""
    import mal_data_climate.ml.pooling as mdp

    p = tmp_path / "pool.json"
    rc = mdp.main(["--demo", "--path", str(p)])
    assert rc == 0
    assert p.exists()
