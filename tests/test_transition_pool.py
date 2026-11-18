"""Tests para GLOBAL-005: pool incremental de transiciones por bioma."""

import json
from pathlib import Path

import numpy as np
import pytest

from mal_data_climate.ml.transition_pool import TransitionPool


def test_add_and_len():
    pool = TransitionPool()
    pool.add(0, 0, 0, 1)
    pool.add(1, 2, 2, 0)
    assert len(pool) == 2


def test_add_validates_ranges():
    pool = TransitionPool()
    with pytest.raises(ValueError):
        pool.add(4, 0, 0, 0)  # bioma fuera de rango
    with pytest.raises(ValueError):
        pool.add(0, 3, 0, 0)  # estado fuera de rango


def test_counts_shape():
    pool = TransitionPool()
    pool.add(0, 0, 0, 1)
    c = pool.counts()
    assert c.shape == (4, 3, 3, 3)
    assert c[0, 0, 0, 1] == 1


def test_estimate_row_sums_to_one():
    pool = TransitionPool()
    for _ in range(50):
        pool.add(0, 0, 0, 1)
    M = pool.estimate()
    assert M.shape == (4, 3, 3, 3)
    # matriz con datos suma a 1
    assert abs(M[0, 0, 0].sum() - 1.0) < 1e-9
    # matriz sin datos es uniforme
    assert abs(M[1, 0, 0].sum() - 1.0) < 1e-9
    assert abs(M[1, 0, 0, 0] - 1.0 / 3) < 1e-9


def test_reproducible_from_pool():
    pool1 = TransitionPool()
    pool2 = TransitionPool()
    obs = [(0, 1, 2, 0), (1, 0, 1, 2), (2, 2, 0, 1)]
    for b, s, e, n in obs:
        pool1.add(b, s, e, n)
        pool2.add(b, s, e, n)
    np.testing.assert_allclose(pool1.estimate(), pool2.estimate())


def test_persistence_roundtrip(tmp_path):
    path = tmp_path / "pool.json"
    pool = TransitionPool()
    pool.add(0, 0, 0, 1)
    pool.add(2, 1, 1, 2)
    pool.save(path)
    assert path.exists()

    loaded = TransitionPool(path)
    assert len(loaded) == 2
    np.testing.assert_allclose(loaded.estimate(), pool.estimate())


def test_add_many():
    pool = TransitionPool()
    records = [{"bioma": 0, "start_state": 0, "enso_phase": 0, "next_state": 1}, {"bioma": 1, "start_state": 1, "enso_phase": 1, "next_state": 2}]
    n = pool.add_many(records)
    assert n == 2
    assert len(pool) == 2


def test_skill_by_bioma():
    pool = TransitionPool()
    for _ in range(10):
        pool.add(0, 0, 0, 1)
    skill = pool.skill_by_bioma()
    assert 0 in skill
    assert 0.0 <= skill[0] <= 1.0


def test_main_demo(tmp_path):
    import mal_data_climate.ml.transition_pool as tp

    rc = tp.main(["--path", str(tmp_path / "p.json"), "--demo"])
    assert rc == 0
    assert (tmp_path / "p.json").exists()
