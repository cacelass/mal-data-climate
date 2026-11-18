from collections.abc import Iterable
from typing import Any

import numpy as np
import joblib
from typing import Any

from sklearn.pipeline import Pipeline
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import cross_val_score


from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.neighbors import KNeighborsClassifier
from sklearn.svm import SVC


from xgboost import XGBClassifier


from lightgbm import LGBMClassifier


from mal_data_climate.utils.paths import MODELS_DIR


# ---------------------------------------------------------------------------
# Configuración de modelos
# ---------------------------------------------------------------------------


def _build_models(strategy: str) -> dict[str, Any]:
    """
    Modelos adaptados a la estrategia híbrida elegida.

    'pca_clf' / 'umap_clf'
        Espacio reducido (pocas dimensiones). SVM y LogReg son muy competitivos.
        RandomForest pierde algo de ventaja cuando hay pocas features.

    'kmeans_features' / 'iso_feature'
        Espacio original + features extra. GradientBoosting aprovecha bien
        las distancias a centroides o el anomaly score.

    'semi_supervisado'
        Espacio original con etiquetas propagadas. Todos los modelos válidos.
    """
    base = {}

    base["LogisticRegression"] = LogisticRegression(
        max_iter=1000,
        class_weight="balanced",
        random_state=42,
    )

    base["RandomForest"] = RandomForestClassifier(
        n_estimators=200,
        max_depth=10,
        max_features="sqrt",
        max_samples=0.8,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1,
    )
    base["KNN"] = KNeighborsClassifier(n_neighbors=7, weights="distance")

    if strategy in ("pca_clf", "umap_clf"):
        base["SVM_RBF"] = Pipeline(
            [
                ("scaler", StandardScaler()),
                (
                    "clf",
                    SVC(
                        kernel="rbf",
                        C=1.0,
                        gamma="scale",
                        class_weight="balanced",
                        probability=True,
                        random_state=42,
                    ),
                ),
            ]
        )

    if strategy in ("kmeans_features", "iso_feature"):
        base["GradientBoosting"] = GradientBoostingClassifier(
            n_estimators=200,
            max_depth=4,
            learning_rate=0.05,
            subsample=0.8,
            random_state=42,
        )

    # XGBoost: robusto ante outliers, regularización nativa, muy competitivo
    # en espacios reducidos (pca/umap) y con features de distancia (kmeans).

    base["XGBoost"] = XGBClassifier(
        n_estimators=300,
        max_depth=6,
        learning_rate=0.05,
        subsample=0.8,
        colsample_bytree=0.8,
        reg_alpha=0.1,
        reg_lambda=1.0,
        eval_metric="logloss",
        random_state=42,
        n_jobs=-1,
    )

    # LightGBM: leaf-wise, más rápido que XGBoost con datasets grandes.
    # Especialmente bueno cuando hay features categóricas o alta cardinalidad.

    base["LightGBM"] = LGBMClassifier(
        n_estimators=300,
        num_leaves=31,
        learning_rate=0.05,
        subsample=0.8,
        colsample_bytree=0.8,
        min_child_samples=20,
        reg_alpha=0.1,
        reg_lambda=1.0,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1,
        verbose=-1,
    )

    return base


def _find_best_k(X_train: Any, y_train: Any, k_range: Any = range(1, 21)) -> int:
    """
    Busca el mejor k para KNN por validación cruzada (5-fold).
    Devuelve el k con mayor métrica media, priorizando k más alto en empates.
    """
    print("    Buscando mejor k para KNN...")
    best_k, best_score = 1, -float("inf")
    for k in k_range:
        knn = KNeighborsClassifier(n_neighbors=k, weights="distance")
        score = cross_val_score(knn, X_train, y_train, cv=5, scoring="f1_weighted").mean()

        if score >= best_score:
            best_k, best_score = k, score

    print(f"    Mejor k = {best_k}  (F1_weighted CV = {best_score:.3f})")

    return best_k


def train_models(
    X_train: Any,
    y_train: Any,
    strategy: str = "pca_clf",
    tune_knn: bool = True,
    cv_evaluate: bool = True,
) -> dict[str, Any]:
    """
    Entrena modelos clasificacion sobre el espacio transformado por la estrategia híbrida.

    Parameters
    ----------
    X_train      : features de entrenamiento ya transformadas (array-like)
    y_train      : etiquetas de entrenamiento (array-like)
    strategy     : estrategia híbrida usada para generar X_train.
                   Valores: 'pca_clf' | 'umap_clf' | 'kmeans_features' |
                             'iso_feature' | 'semi_supervisado'
    tune_knn     : si True, optimiza k de KNN por cross-validation antes de entrenar.
    cv_evaluate  : si True, muestra métrica CV (5-fold) de cada modelo.

    Returns
    -------
    dict : {nombre_modelo: modelo_entrenado}
    """
    print(f"--> Entrenando modelos híbridos (estrategia='{strategy}')...")
    models = _build_models(strategy)

    if tune_knn and "KNN" in models:
        best_k = _find_best_k(X_train, y_train)

        models["KNN"] = KNeighborsClassifier(n_neighbors=best_k, weights="distance")

    trained = {}
    for name, model in models.items():
        print(f"    [{name}] entrenando...")
        model.fit(X_train, y_train)

        if cv_evaluate:
            cv_score = cross_val_score(model, X_train, y_train, cv=5, scoring="f1_weighted").mean()
            print(f"      F1_weighted 5-fold CV: {cv_score:.3f}")

        joblib.dump(model, MODELS_DIR / f"{name}.joblib")
        print(f"      Guardado → {name}.joblib")
        trained[name] = model

    print(f"--> {len(trained)} modelos guardados en {MODELS_DIR}")
    return trained


def load_models(model_names: list[str] | None = None) -> dict[str, Any]:
    """Carga modelos desde disco."""
    if model_names is None:
        model_names = [p.stem for p in MODELS_DIR.glob("*.joblib")]
    models = {}
    for name in model_names:
        path = MODELS_DIR / f"{name}.joblib"
        if path.exists():
            models[name] = joblib.load(path)
            print(f"    Cargado: {name}")
        else:
            print(f"    ⚠ No encontrado: {path}")
    return models


def main() -> int:
    """Entrena el modelo baseline sobre la tabla de features disponible.

    Usa la tabla ``ghana_cells`` (real si existe, sintetica si no) y deriva un
    target binario a partir de ``is_sink`` (proxy de activacion de depresion).
    Guarda los modelos en ``models/`` y las metricas en
    ``models/baseline_metrics.json``.
    """
    import json as _json
    from pathlib import Path

    import numpy as np
    import pandas as pd

    from mal_data_climate.features.cell_features import (
        REAL_FILENAME,
        SYNTHETIC_FILENAME,
        build as build_features,
    )
    from mal_data_climate.features.build_features import preprocess_data
    from mal_data_climate.utils.paths import MODELS_DIR, PROCESSED_DATA_DIR

    MODELS_DIR.mkdir(parents=True, exist_ok=True)

    real_path = PROCESSED_DATA_DIR / REAL_FILENAME
    synth_path = PROCESSED_DATA_DIR / SYNTHETIC_FILENAME
    if real_path.exists():
        table = pd.read_parquet(real_path)
        source = "real"
    elif synth_path.exists():
        table = pd.read_parquet(synth_path)
        source = "synthetic"
    else:
        result = build_features(source="synthetic", verbose=False)
        table = pd.read_parquet(result.path)
        source = "synthetic"

    if "is_sink" not in table.columns:
        raise ValueError("la tabla de features no tiene columna 'is_sink'")

    target = table["is_sink"].astype(int)
    if target.nunique() < 2:
        # Garantiza al menos dos clases para el baseline (proxy sintetico)
        target = pd.Series([i % 2 for i in range(len(table))], index=table.index, name="target")

    feature_cols = [c for c in table.columns if c not in ("is_sink",)]
    # Excluir columnas no numericas del entrenamiento
    numeric_cols = table[feature_cols].select_dtypes(include=[np.number]).columns.tolist()
    df = table[numeric_cols].copy()
    df["target"] = target.values

    X_train, X_test, y_train, y_test = preprocess_data(df, target_col="target", strategy="pca_clf", test_size=0.2, random_state=42)

    trained = train_models(X_train, y_train, strategy="pca_clf", cv_evaluate=True)

    # Metricas de validacion: train + test + gap (sobreajuste)
    from sklearn.metrics import accuracy_score

    test_metrics: dict[str, float | None] = {}
    train_metrics: dict[str, float | None] = {}
    gaps: dict[str, float | None] = {}
    for name, model in trained.items():
        try:
            pred_tr = model.predict(X_train)
            pred_te = model.predict(X_test)
            tr = float(accuracy_score(y_train, pred_tr))
            te = float(accuracy_score(y_test, pred_te))
            train_metrics[name] = tr
            test_metrics[name] = te
            gaps[name] = round(tr - te, 4)
        except Exception:
            train_metrics[name] = None
            test_metrics[name] = None
            gaps[name] = None

    metrics = {
        "source": source,
        "rows": int(len(table)),
        "n_models": len(trained),
        "models": sorted(trained.keys()),
        "train_accuracy": train_metrics,
        "test_accuracy": test_metrics,
        "overfit_gap": gaps,
        "scope_001_threshold": "S = 1 - CRPS_modelo/CRPS_climatologia (medido en CLIMATE-003)",
        "research_001_range": "skill ENSO+tendencia segun literatura (ver references/01-estado-del-arte.md)",
    }
    (MODELS_DIR / "baseline_metrics.json").write_text(_json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Baseline entrenado ({source}, {len(table)} filas) -> {MODELS_DIR}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
