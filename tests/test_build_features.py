"""
test_build_features.py — Tests para mal_data_climate/features/build_features.py
"""
import numpy as np
import pandas as pd
import pytest












from mal_data_climate.features.build_features import (
    preprocess_data,
    _strategy_pca,
    _strategy_kmeans_features,
    _strategy_iso_feature,
)


@pytest.mark.smoke
def test_preprocess_data_pca_clf(df_with_target, patch_paths):
    """Estrategia pca_clf: debe guardar scaler.joblib y pca.joblib."""
    preprocess_data(df_with_target, target_col="target", strategy="pca_clf")
    assert (patch_paths["ARTIFACTS_DIR"] / "scaler.joblib").exists()
    assert (patch_paths["ARTIFACTS_DIR"] / "pca.joblib").exists()


def test_preprocess_data_kmeans_features(df_with_target, patch_paths):
    """Estrategia kmeans_features: debe aumentar el nº de columnas."""
    n_clusters = 3
    n_orig = df_with_target.shape[1] - 1  # sin target
    X_train, X_test, _, _ = preprocess_data(
        df_with_target, target_col="target",
        strategy="kmeans_features", n_clusters=n_clusters,
    )
    # original + n_clusters distancias + 1 label
    assert X_train.shape[1] == n_orig + n_clusters + 1


def test_preprocess_data_iso_feature(df_with_target, patch_paths):
    """Estrategia iso_feature: debe añadir 1 columna extra (anomaly score)."""
    n_orig = df_with_target.shape[1] - 1  # sin target
    X_train, X_test, _, _ = preprocess_data(
        df_with_target, target_col="target", strategy="iso_feature"
    )
    assert X_train.shape[1] == n_orig + 1


def test_preprocess_data_invalid_strategy(df_with_target, patch_paths):
    """Una estrategia desconocida debe lanzar ValueError."""
    with pytest.raises(ValueError, match="Estrategia desconocida"):
        preprocess_data(
            df_with_target, target_col="target", strategy="no_existe"
        )


def test_preprocess_data_semi_supervisado(df_with_target, patch_paths):
    """Estrategia semi_supervisado: debe propagar etiquetas."""
    X_train, X_test, y_train, y_test = preprocess_data(
        df_with_target, target_col="target", strategy="semi_supervisado"
    )
    # No debe haber -1 en y_train ni y_test (etiquetas propagadas)
    assert -1 not in set(y_train)


def test_strategy_pca_reduces_dimensions(patch_paths):
    """_strategy_pca debe reducir dimensiones con datos correlacionados."""
    np.random.seed(42)
    # Datos con correlación fuerte: 10 features derivadas de 2 factores latentes
    factors = np.random.randn(200, 2)
    X = factors @ np.random.randn(2, 10) + np.random.randn(200, 10) * 0.1
    y = (factors[:, 0] > 0).astype(int)
    X_pca, y_out = _strategy_pca(X, y, pca_variance=0.95)
    assert X_pca.shape[0] == 200
    assert X_pca.shape[1] < 10
    assert (patch_paths["ARTIFACTS_DIR"] / "pca.joblib").exists()


def test_strategy_kmeans_features_shape(patch_paths):
    """_strategy_kmeans_features debe añadir n_clusters + 1 columnas extra."""
    X = np.random.randn(100, 5)
    y = np.random.randint(0, 2, 100)
    X_new, _ = _strategy_kmeans_features(X, y, n_clusters=4, random_state=42)
    assert X_new.shape == (100, 5 + 4 + 1)


def test_scaler_fit_on_train_only(df_with_target, patch_paths):
    """El scaler debe ajustarse solo con los datos de train, no con todo el dataset."""
    from sklearn.model_selection import train_test_split
    from mal_data_climate.features.build_features import preprocess_data
    import joblib
    import numpy as np

    df = df_with_target.copy()
    X = df.drop(columns=["target"])
    y = df["target"]
    idx_train, idx_test = train_test_split(
        np.arange(len(df)), test_size=0.2, random_state=42, stratify=y,
    )
    expected_train_mean = X.iloc[idx_train].mean().to_numpy(dtype=float)

    preprocess_data(df, target_col="target", strategy="pca_clf", test_size=0.2, random_state=42)
    scaler = joblib.load(patch_paths["ARTIFACTS_DIR"] / "scaler.joblib")

    assert np.allclose(scaler.mean_, expected_train_mean, atol=1e-9)
    full_mean = X.mean().to_numpy(dtype=float)
    assert not np.array_equal(scaler.mean_, full_mean)
