"""Tests para CLIMATE-010: indice de prioridad de depresiones."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from mal_data_climate.ml.priority_index import compute_priority_index


def _sample_cells(n: int = 20, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    df = pd.DataFrame(
        {
            "lat": rng.uniform(4.5, 11.5, size=n),
            "lon": rng.uniform(-3.5, 1.5, size=n),
            "is_sink": [i % 3 == 0 for i in range(n)],
            "humid_season_length_months": rng.integers(3, 9, size=n),
            "gsw_occurrence_max": rng.uniform(0, 60, size=n),
            "elev_mean_m": rng.uniform(100, 800, size=n),
        }
    )
    return df


def test_compute_priority_index_shape_and_columns():
    cells = _sample_cells()
    ranking = compute_priority_index(cells)
    assert list(ranking.columns) == ["depresion_id", "region", "lat", "lon", "indice_prioridad", "prob_activacion_historica"]
    n_sinks = int(cells["is_sink"].sum())
    assert len(ranking) == n_sinks
    assert ranking["indice_prioridad"].is_monotonic_decreasing


def test_compute_priority_index_top_n():
    cells = _sample_cells(n=30)
    ranking = compute_priority_index(cells, top_n=3)
    assert len(ranking) == min(3, int(cells["is_sink"].sum()))


def test_compute_priority_index_empty_sinks():
    cells = _sample_cells()
    cells["is_sink"] = False
    ranking = compute_priority_index(cells)
    assert len(ranking) == 0
    assert list(ranking.columns) == ["depresion_id", "region", "lat", "lon", "indice_prioridad", "prob_activacion_historica"]


def test_prob_activacion_in_range():
    cells = _sample_cells()
    ranking = compute_priority_index(cells)
    assert (ranking["prob_activacion_historica"] >= 0).all()
    assert (ranking["prob_activacion_historica"] <= 1).all()


def test_main_runs(tmp_path):
    import mal_data_climate.ml.priority_index as pi
    from mal_data_climate.features.cell_features import build as build_features

    res = build_features(source="synthetic", output_dir=tmp_path, verbose=False)
    import pandas as pd

    cells = pd.read_parquet(res.path)
    # ensure is_sink column exists
    assert "is_sink" in cells.columns
    rc = pi.main(["--output-dir", str(tmp_path)])
    assert rc == 0
    assert (tmp_path / "depression_priority_index.parquet").exists()
    assert (tmp_path / "depression_priority_index.csv").exists()
