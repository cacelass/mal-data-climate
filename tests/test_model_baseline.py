"""Tests para MODEL-001: baseline entrenado y evaluado."""

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_make_train_produces_models(tmp_path, monkeypatch):
    """make train guarda modelos en models/ (criterio 1)."""
    import mal_data_climate.models.train_model as tm

    # Redirigir MODELS_DIR y PROCESSED_DATA_DIR a tmp
    models_dir = tmp_path / "models"
    processed_dir = tmp_path / "processed"
    models_dir.mkdir(exist_ok=True)
    processed_dir.mkdir(exist_ok=True)
    monkeypatch.setattr(tm, "MODELS_DIR", models_dir)
    # patch paths module too
    import mal_data_climate.utils.paths as p

    monkeypatch.setattr(p, "MODELS_DIR", models_dir)
    monkeypatch.setattr(p, "PROCESSED_DATA_DIR", processed_dir)

    # Crear tabla de features sintetica minima
    import numpy as np
    import pandas as pd

    rng = np.random.default_rng(0)
    n = 60
    df = pd.DataFrame(
        {
            "feat_a": rng.normal(size=n),
            "feat_b": rng.normal(size=n),
            "is_sink": (rng.random(n) > 0.5).astype(int),
        }
    )
    from mal_data_climate.features.cell_features import SYNTHETIC_FILENAME

    df.to_parquet(processed_dir / "ghana_cells.synthetic.parquet", index=False)

    rc = tm.main()
    assert rc == 0
    assert (models_dir / "baseline_metrics.json").exists()
    metrics = json.loads((models_dir / "baseline_metrics.json").read_text())
    assert metrics["n_models"] >= 1
    assert len(list(models_dir.glob("*.joblib"))) >= 1


def test_baseline_metrics_has_test_accuracy():
    """Las metricas de validacion quedan registradas (criterio 2)."""
    metrics_path = ROOT / "models" / "baseline_metrics.json"
    if not metrics_path.exists():
        pytest.skip("sin modelo entrenado")
    metrics = json.loads(metrics_path.read_text())
    assert "test_accuracy" in metrics
    assert "train_accuracy" in metrics
    assert "overfit_gap" in metrics
    assert isinstance(metrics["test_accuracy"], dict)
