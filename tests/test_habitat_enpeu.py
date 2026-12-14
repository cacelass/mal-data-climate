"""Tests para HAB-002: adaptación del método En-Peu a charcas.

Cubre: builder reproducible versionado por hash, targets observados vs
fixture sintética etiquetada, validación espacial por bloques (nunca
aleatoria), baseline trivial + regla física vs RF/HGB y explicación
(permutación + PDP) del mejor modelo.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest

from mal_data_climate.habitat.enpeu import (
    MODEL_ORDER,
    SYNTHETIC_PROVENANCE,
    DatasetConfig,
    DepressionRecord,
    build_dataset,
    compute_metrics,
    evaluate_models,
    main,
    make_synthetic_depressions,
    ml_vs_physical_verdict,
    spatial_block_folds,
)


def _records_with_targets(n: int = 8) -> list[DepressionRecord]:
    return [
        DepressionRecord(
            lat=5.0 + 0.6 * i,
            lon=-2.0 + 0.3 * i,
            area_m2=100.0 * (i + 1),
            geom_depth_m=0.2 * (i + 1),
            slope=0.05 * i,
            distance_to_network_m=100.0 * i,
            depth_m=0.05 * (i + 1),
            duration_days=2.0 * (i + 1),
        )
        for i in range(n)
    ]


@pytest.fixture(scope="module")
def synthetic_evaluation():
    dataset = build_dataset(make_synthetic_depressions(n=240, seed=42), DatasetConfig(seed=42), synthetic_targets=True)
    return dataset, evaluate_models(dataset, n_splits=4, seed=42)


# ---------------------------------------------------------------------------
# Builder + hash
# ---------------------------------------------------------------------------


def test_builder_hash_reproducible_and_sensitive():
    records = _records_with_targets()
    ds1 = build_dataset(records, DatasetConfig(seed=42))
    ds2 = build_dataset(_records_with_targets(), DatasetConfig(seed=42))
    assert ds1.dataset_hash == ds2.dataset_hash
    assert len(ds1.dataset_hash) == 64  # sha256 hex
    int(ds1.dataset_hash, 16)

    changed = _records_with_targets()
    changed[0] = DepressionRecord(
        lat=changed[0].lat,
        lon=changed[0].lon,
        area_m2=changed[0].area_m2,
        geom_depth_m=changed[0].geom_depth_m,
        depth_m=changed[0].depth_m + 1.0,
        duration_days=changed[0].duration_days,
    )
    ds3 = build_dataset(changed, DatasetConfig(seed=42))
    assert ds3.dataset_hash != ds1.dataset_hash


def test_builder_uses_observed_targets_without_synthetic_generation():
    ds = build_dataset(_records_with_targets(4), DatasetConfig(seed=1))
    assert list(ds.depth_m) == pytest.approx([0.05, 0.10, 0.15, 0.20])
    assert ds.provenance != SYNTHETIC_PROVENANCE
    assert ds.feature_names[0] == "area_m2"
    assert "geom_depth_m" in ds.feature_names
    assert "slope" in ds.feature_names
    assert "distance_to_network_m" in ds.feature_names


def test_builder_rejects_missing_targets_and_bad_records():
    records = make_synthetic_depressions(n=3, seed=7)  # sin depth/duration
    with pytest.raises(ValueError, match="sin targets"):
        build_dataset(records, DatasetConfig(seed=7))
    with pytest.raises(ValueError):
        DepressionRecord(lat=5.0, lon=-1.0, area_m2=-1.0, geom_depth_m=0.5)
    with pytest.raises(ValueError):
        build_dataset([], DatasetConfig())


def test_builder_optional_features_become_nan_when_absent():
    records = [DepressionRecord(lat=5.0 + i, lon=-2.0 + i, area_m2=100.0, geom_depth_m=0.5, depth_m=0.1, duration_days=3.0) for i in range(3)]
    ds = build_dataset(records, DatasetConfig())
    slope_col = ds.feature_names.index("slope")
    dist_col = ds.feature_names.index("distance_to_network_m")
    assert np.isnan(ds.x[:, slope_col]).all()
    assert np.isnan(ds.x[:, dist_col]).all()


def test_synthetic_fixture_is_deterministic_and_labeled():
    a = make_synthetic_depressions(n=20, seed=123)
    b = make_synthetic_depressions(n=20, seed=123)
    assert a == b
    assert a != make_synthetic_depressions(n=20, seed=124)

    ds = build_dataset(a, DatasetConfig(seed=123), synthetic_targets=True)
    assert ds.provenance == SYNTHETIC_PROVENANCE
    assert "NOT_real_data" in ds.provenance
    assert (ds.depth_m >= 0).all()
    assert (ds.duration_days >= 0).all()
    # Reproducible byte a byte (mismo n, semilla y config → mismo hash).
    ds_repeat = build_dataset(make_synthetic_depressions(n=20, seed=123), DatasetConfig(seed=123), synthetic_targets=True)
    assert ds.dataset_hash == ds_repeat.dataset_hash


def test_volume_capacity_feature_matches_shape_factor_formula():
    ds = build_dataset(_records_with_targets(2), DatasetConfig(shape_factor=0.5))
    area_col = ds.feature_names.index("area_m2")
    geom_col = ds.feature_names.index("geom_depth_m")
    vol_col = ds.feature_names.index("volume_capacity_m3")
    expected = 0.5 * ds.x[:, area_col] * ds.x[:, geom_col]
    assert ds.x[:, vol_col] == pytest.approx(expected)


# ---------------------------------------------------------------------------
# Validación espacial por bloques
# ---------------------------------------------------------------------------


def test_spatial_folds_never_split_a_block_and_cover_every_sample_once():
    ds_lat = np.array([5.0, 5.1, 5.6, 6.1, 6.2, 6.7], dtype=np.float64)
    ds_lon = np.array([-2.0, -2.1, -2.0, -1.0, -1.1, -1.0], dtype=np.float64)
    folds = spatial_block_folds(ds_lat, ds_lon, block_size_deg=0.5, n_splits=3)
    assert len(folds) == 3

    def block(i: int) -> tuple[int, int]:
        return (math.floor(float(ds_lat[i]) / 0.5), math.floor(float(ds_lon[i]) / 0.5))

    tested: list[int] = []
    for train_idx, test_idx in folds:
        train_blocks = {block(int(i)) for i in train_idx}
        test_blocks = {block(int(i)) for i in test_idx}
        assert train_blocks.isdisjoint(test_blocks)  # ningún bloque partido
        tested.extend(int(i) for i in test_idx)
    assert sorted(tested) == list(range(6))  # cada muestra, test una sola vez


def test_spatial_folds_are_deterministic():
    lat = np.linspace(4.8, 6.8, 50).astype(np.float64)
    lon = np.linspace(-2.5, -0.5, 50).astype(np.float64)
    folds_a = spatial_block_folds(lat, lon, 0.5, 4)
    folds_b = spatial_block_folds(lat, lon, 0.5, 4)
    for (train_a, test_a), (train_b, test_b) in zip(folds_a, folds_b, strict=True):
        assert np.array_equal(train_a, train_b)
        assert np.array_equal(test_a, test_b)


def test_spatial_folds_rejects_single_block():
    lat = np.array([5.0, 5.1], dtype=np.float64)
    lon = np.array([-1.9, -1.8], dtype=np.float64)  # mismo bloque: lat 10, lon -4
    with pytest.raises(ValueError, match="bloques espaciales"):
        spatial_block_folds(lat, lon, block_size_deg=0.5, n_splits=2)


# ---------------------------------------------------------------------------
# Métricas y evaluación (baseline trivial → regla física → ML)
# ---------------------------------------------------------------------------


def test_compute_metrics_perfect_prediction():
    y = np.array([1.0, 2.0, 3.0])
    metrics = compute_metrics(y, y.copy())
    assert metrics["r2"] == pytest.approx(1.0)
    assert metrics["rmse"] == pytest.approx(0.0)
    assert metrics["mae"] == pytest.approx(0.0)


def test_evaluation_declares_mean_baseline_before_modeling(synthetic_evaluation):
    _dataset, evaluation = synthetic_evaluation
    for target in ("depth_m", "duration_days"):
        assert list(evaluation.metrics[target].keys()) == list(MODEL_ORDER)
        assert list(evaluation.metrics[target].keys())[0] == "mean_baseline"
        # El predictor media OOF no explica nada (R² ≈ 0).
        assert evaluation.metrics[target]["mean_baseline"]["r2"] < 0.05


def test_evaluation_models_beat_mean_baseline_on_both_targets(synthetic_evaluation):
    _dataset, evaluation = synthetic_evaluation
    for target in ("depth_m", "duration_days"):
        mean_rmse = evaluation.metrics[target]["mean_baseline"]["rmse"]
        for model in ("physical_rule_geom_depth", "random_forest", "hist_gradient_boosting"):
            metrics = evaluation.metrics[target][model]
            assert metrics["rmse"] < mean_rmse
            assert metrics["r2"] > 0.5
            assert metrics["mae"] >= 0
            assert all(math.isfinite(v) for v in metrics.values())


def test_best_ml_model_and_explanations(synthetic_evaluation):
    dataset, evaluation = synthetic_evaluation
    assert set(evaluation.best_ml_model) == {"depth_m", "duration_days"}

    for target in ("depth_m", "duration_days"):
        explanation = evaluation.explanations[target]
        names = [name for name, _value in explanation.permutation_importance]
        values = [value for _name, value in explanation.permutation_importance]
        assert names[0] == "geom_depth_m"  # la geometría manda en la fixture
        assert values == sorted(values, reverse=True)
        # PDP sobre todas las features numéricas, grid y promedio alineados.
        assert set(explanation.pdp) == set(dataset.feature_names)
        grid_depth, average_depth = explanation.pdp["geom_depth_m"]
        assert len(grid_depth) == len(average_depth) >= 5
        assert average_depth[-1] > average_depth[0]

    verdict = ml_vs_physical_verdict(evaluation.metrics["depth_m"])
    assert isinstance(verdict, str) and verdict  # explícito, sea sí o no


def test_evaluation_is_deterministic(synthetic_evaluation):
    dataset, evaluation = synthetic_evaluation
    repeat = evaluate_models(dataset, n_splits=4, seed=42)
    for target in ("depth_m", "duration_days"):
        for model in MODEL_ORDER:
            assert repeat.metrics[target][model]["rmse"] == pytest.approx(evaluation.metrics[target][model]["rmse"])


# ---------------------------------------------------------------------------
# Demo CLI y doc de referencia
# ---------------------------------------------------------------------------


def test_main_demo_prints_comparative_table(capsys):
    assert main(["--demo", "--n", "120", "--seed", "7"]) == 0
    out = capsys.readouterr().out
    assert "SINTÉTICA" in out
    assert "dataset_hash" in out
    for token in ("mean_baseline", "physical_rule_geom_depth", "random_forest", "hist_gradient_boosting", "depth_m", "duration_days"):
        assert token in out


def test_main_without_demo_returns_usage_code(capsys):
    assert main([]) == 2
    assert "usage" in capsys.readouterr().out.lower()


def test_reference_doc_records_inventory_license_and_verdict():
    doc_path = Path(__file__).parents[1] / "docs" / "references" / "12-enpeu-charcas.md"
    text = doc_path.read_text(encoding="utf-8")
    assert "ANFAIA/En-Peu" in text
    assert "se reutiliza el método" in text
    assert "no el código" in text
    for classification in ("reutilizable", "sustituible", "inaplicable"):
        assert classification in text
    assert "fixture sintética" in text
    assert "NO aporta" in text  # veredicto honesto sobre la fixture
    assert "586114fe" in text  # hash del demo fijado en el doc
