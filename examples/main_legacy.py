# DEPRECADO (PIPE-001) — archivo historico, NO usar en produccion.
# Contenido original del main.py raiz (pipeline generico PCA/UMAP/KNN/RF/XGB),
# movido tal cual a examples/main_legacy.py. El pipeline unico vigente es
# mal_data_climate.pipeline; main.py en la raiz es solo un shim de deprecacion.
"""
Punto de entrada principal del proyecto.
Ejecutar: python main.py [--pipeline]
"""

import sys


# Pipeline híbrido: combina técnicas no supervisadas y supervisadas.
#
# Estrategias disponibles (configura STRATEGY):
#
#   'pca_clf'        → PCA → clasificador supervisado
#                      Reduce dimensionalidad antes del modelado.
#                      Útil cuando hay muchas features correladas.
#
#   'umap_clf'       → UMAP → clasificador supervisado
#                      Reducción no lineal; mejor que PCA cuando las
#                      relaciones entre variables son complejas.
#
#   'kmeans_features'→ KMeans → distancias a centroides como nuevas
#                      features → clasificador supervisado.
#                      El clustering actúa como extractor de features.
#
#   'iso_feature'    → IsolationForest → anomaly score como feature extra
#                      → clasificador supervisado.
#                      Útil cuando la anomalía es predictiva del target.
#
#   'semi_supervisado'→ LabelSpreading sobre datos parcialmente etiquetados
#                      → propaga etiquetas → entrena clasificador.
#                      Útil cuando solo una parte del dataset tiene labels.
from mal_data_climate.data.make_dataset import load_data
from mal_data_climate.features.build_features import preprocess_data
from mal_data_climate.models.train_model import train_models

from mal_data_climate.models.predict_model import evaluate_models, DECISION_THRESHOLD, try_model

from mal_data_climate.visualization.visualize import (
    plot_distributions,
    plot_correlation_matrix,
    plot_class_balance,
    plot_pca_variance,
    plot_umap,
    plot_feature_importance,
)

# ---------------------------------------------------------------------------
# Configuracion
# ---------------------------------------------------------------------------
DATA_FILE = "dataset.csv"
TARGET_COL = "target"
TEST_SIZE = 0.2

THRESHOLD = DECISION_THRESHOLD


# Estrategia híbrida (ver docstring del módulo)
STRATEGY = "pca_clf"  # ← ajusta
N_CLUSTERS = 5  # para kmeans_features
LABELED_FRACTION = 0.3  # para semi_supervisado


def run_full_pipeline() -> None:
    print("=" * 60)
    print(f"Pipeline híbrido — estrategia: {STRATEGY}")
    print("=" * 60)

    print("\n1. Cargando datos...")
    df = load_data(DATA_FILE)
    print(f"   Shape: {df.shape}")

    print("\n2. EDA visual...")
    plot_distributions(df, target_col=TARGET_COL)
    plot_correlation_matrix(df)
    plot_class_balance(df, target_col=TARGET_COL)

    print("\n3. Preprocesando...")
    X_train, X_test, y_train, y_test = preprocess_data(
        df,
        target_col=TARGET_COL,
        test_size=TEST_SIZE,
        strategy=STRATEGY,
        n_clusters=N_CLUSTERS,
        labeled_fraction=LABELED_FRACTION,
    )

    print("\n4. Visualizando espacio reducido...")
    if STRATEGY in ("pca_clf",):
        import joblib
        from mal_data_climate.utils.paths import ARTIFACTS_DIR

        try:
            pca = joblib.load(ARTIFACTS_DIR / "pca.joblib")
            plot_pca_variance(pca)
        except FileNotFoundError:
            pass
    if STRATEGY in ("umap_clf",):
        plot_umap(X_train, labels=y_train.values)

    print("\n5. Entrenando modelos...")
    models = train_models(X_train, y_train, strategy=STRATEGY, tune_knn=True)

    print("\n6. Evaluando...")

    df_results = evaluate_models(models, X_train, y_train, X_test, y_test, threshold=THRESHOLD)

    import pandas as pd
    from mal_data_climate.utils.paths import PROCESSED_DATA_DIR

    try:
        feature_names = pd.read_csv(PROCESSED_DATA_DIR / "X_train.csv").columns.tolist()
    except FileNotFoundError:
        feature_names = [f"feature_{i}" for i in range(X_train.shape[1])]

    print("\n7. Importancia de variables...")

    plot_feature_importance(models, feature_names)

    print("\n" + "=" * 60)
    print("Pipeline completado.")
    if not df_results.empty:
        best = df_results.sort_values("Acc_test", ascending=False).iloc[0]

        print(f"Mejor modelo: {best.to_dict()}")


def main():
    if "--pipeline" in sys.argv:
        run_full_pipeline()
        return
    print("=" * 60)
    accion = input("Ejecutar pipeline completo (0) o probar el modelo con tus datos (1)? (0/1): ").strip()
    if accion == "0":
        run_full_pipeline()
    elif accion == "1":
        try_model()
    else:
        print("Opción no válida. Ejecutando pipeline completo por defecto.")
        run_full_pipeline()


if __name__ == "__main__":
    main()
